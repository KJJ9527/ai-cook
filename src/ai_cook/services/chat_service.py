"""会话业务层：从数据库装载历史、超限摘要、组装多模态消息并持久化。

图本身不保存会话状态，历史完全以 MySQL 中的 messages 为准。
"""

import asyncio
import json
from collections.abc import AsyncIterator

from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, HumanMessage
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_cook.core.config import Settings, get_settings
from ai_cook.infra.db import session_factory
from ai_cook.infra.models import ChatThread, Message, utcnow
from ai_cook.infra.storage import image_data_url

SUMMARY_PROMPT = (
    "请把下面的对话压缩成一段简洁摘要，只输出摘要正文。必须保留：用户的健康目标与身体状况、"
    "饮食偏好和忌口、已经给出的菜谱与烹饪建议、待跟进事项。不要编造对话中没有的信息。"
)


def _text_of(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part.get("text", "") for part in content if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def _estimate_tokens(text: str) -> int:
    """粗估：中文约 1 字 1 token，这里按 1 字符 ≈ 0.5 token 保守计算。"""
    return max(1, len(text) // 2)


class ChatService:
    def __init__(
        self,
        text_graph: CompiledStateGraph,
        vision_graph: CompiledStateGraph,
        summarizer: object,
        settings: Settings | None = None,
    ) -> None:
        self._text_graph = text_graph
        self._vision_graph = vision_graph
        self._summarizer = summarizer
        self._settings = settings or get_settings()

    async def answer(
        self,
        db: AsyncSession,
        thread: ChatThread,
        message: str,
        attachments: list[dict[str, str]] | None = None,
    ) -> str:
        attachments = attachments or []
        history = await self._load_history(db, thread.id)
        await self._maybe_summarize(db, thread, history)
        await self._save_user_message(db, thread, message, attachments)

        with_images = any(a.get("kind") == "image" for a in attachments)
        graph = self._vision_graph if with_images else self._text_graph
        result = await graph.ainvoke(
            {
                "messages": self._build_messages(history, thread, message, attachments, with_images),
                "summary": thread.summary,
            }
        )
        answer = _text_of(result["messages"][-1].content)
        await self._save_assistant_message(db, thread, answer)
        return answer

    async def stream(
        self,
        db: AsyncSession,
        thread: ChatThread,
        message: str,
        attachments: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[dict[str, str]]:
        attachments = attachments or []
        history = await self._load_history(db, thread.id)
        await self._maybe_summarize(db, thread, history)
        await self._save_user_message(db, thread, message, attachments)

        with_images = any(a.get("kind") == "image" for a in attachments)
        graph = self._vision_graph if with_images else self._text_graph
        state = {
            "messages": self._build_messages(history, thread, message, attachments, with_images),
            "summary": thread.summary,
        }

        parts: list[str] = []
        cancelled = False
        try:
            async for chunk, _metadata in graph.astream(state, stream_mode="messages"):
                if isinstance(chunk, AIMessageChunk):
                    text = _text_of(chunk.content)
                    if text:
                        parts.append(text)
                        yield {"event": "token", "data": json.dumps({"text": text}, ensure_ascii=False)}
        except asyncio.CancelledError:
            # 客户端点「停止」会断开 SSE，请求会话随后会被关闭，用独立会话补存已生成内容
            cancelled = True
            raise
        finally:
            text = "".join(parts)
            if text.strip():
                if cancelled:
                    asyncio.create_task(self._save_partial_detached(thread.id, text))
                else:
                    await self._save_assistant_message(db, thread, text)

        yield {"event": "done", "data": json.dumps({"thread_id": thread.id}, ensure_ascii=False)}

    async def _load_history(self, db: AsyncSession, thread_id: str) -> list[Message]:
        result = await db.execute(
            select(Message).where(Message.thread_id == thread_id).order_by(Message.id)
        )
        return list(result.scalars())

    def _pending(self, thread: ChatThread, history: list[Message]) -> list[Message]:
        cutoff = thread.summary_upto_id or 0
        return [m for m in history if m.id > cutoff]

    def _tokens_of(self, messages: list[Message]) -> int:
        return sum(
            _estimate_tokens(m.content or "") + 800 * len(m.attachments or []) for m in messages
        )

    async def _maybe_summarize(
        self, db: AsyncSession, thread: ChatThread, history: list[Message]
    ) -> None:
        pending = self._pending(thread, history)
        if self._tokens_of(pending) < self._settings.summary_trigger_tokens:
            return

        keep = self._settings.history_keep_messages
        older = pending[:-keep] if len(pending) > keep else pending[:-1]
        if not older:
            return

        transcript = "\n".join(
            f"{'用户' if m.role == 'user' else '助手'}：{m.content}"
            + (f"（附 {len(m.attachments)} 个附件）" if m.attachments else "")
            for m in older
        )
        previous = f"已有摘要：\n{thread.summary}\n\n" if thread.summary else ""
        result = await self._summarizer.ainvoke(  # type: ignore[attr-defined]
            f"{SUMMARY_PROMPT}\n\n{previous}需要压缩的对话：\n{transcript}"
        )
        summary = _text_of(result.content).strip()
        if not summary:
            return

        thread.summary = summary
        thread.summary_upto_id = older[-1].id
        thread.updated_at = utcnow()
        await db.commit()

    async def _save_user_message(
        self,
        db: AsyncSession,
        thread: ChatThread,
        message: str,
        attachments: list[dict[str, str]],
    ) -> None:
        if thread.title is None:
            thread.title = (message.strip() or "新对话")[:50]
        thread.updated_at = utcnow()
        db.add(
            Message(
                thread_id=thread.id,
                role="user",
                content=message,
                attachments=attachments,
            )
        )
        await db.commit()

    async def _save_assistant_message(
        self, db: AsyncSession, thread: ChatThread, content: str
    ) -> None:
        if not content.strip():
            return
        thread.updated_at = utcnow()
        db.add(Message(thread_id=thread.id, role="assistant", content=content, attachments=[]))
        await db.commit()

    async def _save_partial_detached(self, thread_id: str, content: str) -> None:
        """请求被取消后单独落库，使用独立会话避免随请求一起关闭。"""
        async with session_factory() as session:
            thread = await session.get(ChatThread, thread_id)
            if thread is not None:
                thread.updated_at = utcnow()
            session.add(
                Message(thread_id=thread_id, role="assistant", content=content, attachments=[])
            )
            await session.commit()

    def _build_messages(
        self,
        history: list[Message],
        thread: ChatThread,
        message: str,
        attachments: list[dict[str, str]],
        with_images: bool,
    ) -> list[BaseMessage]:
        messages: list[BaseMessage] = []
        for item in self._pending(thread, history):
            if item.role == "user":
                messages.append(
                    HumanMessage(
                        content=self._user_content(
                            item.content, item.attachments or [], with_images
                        )
                    )
                )
            elif item.role == "assistant":
                messages.append(AIMessage(content=item.content))
        messages.append(HumanMessage(content=self._user_content(message, attachments, with_images)))
        return messages

    def _user_content(
        self, text: str, attachments: list[dict], with_images: bool
    ) -> str | list[dict]:
        parts: list[dict] = [{"type": "text", "text": text}]
        for att in attachments:
            kind = att.get("kind")
            filename = att.get("filename") or "文件"
            if kind == "image" and with_images:
                data = image_data_url(self._settings, att.get("url", ""))
                if data:
                    parts.append({"type": "image_url", "image_url": {"url": data}})
                    continue
            label = "图片" if kind == "image" else "视频"
            parts.append({"type": "text", "text": f"[已上传{label}：{filename}]"})
        return parts[0]["text"] if len(parts) == 1 else parts
