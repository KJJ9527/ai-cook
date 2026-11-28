"""会话业务层：不依赖 FastAPI，接口层只做协议转换。"""

import json
from collections.abc import AsyncIterator

from langchain_core.messages import AIMessageChunk, HumanMessage
from langgraph.graph.state import CompiledStateGraph


def _text_of(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part.get("text", "") for part in content if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


class ChatService:
    def __init__(self, graph: CompiledStateGraph) -> None:
        self._graph = graph

    @staticmethod
    def _config(thread_id: str) -> dict[str, dict[str, str]]:
        return {"configurable": {"thread_id": thread_id}}

    async def answer(self, message: str, thread_id: str) -> str:
        result = await self._graph.ainvoke(
            {"messages": [HumanMessage(content=message)]},
            config=self._config(thread_id),
        )
        return _text_of(result["messages"][-1].content)

    async def stream(self, message: str, thread_id: str) -> AsyncIterator[dict[str, str]]:
        async for chunk, _metadata in self._graph.astream(
            {"messages": [HumanMessage(content=message)]},
            config=self._config(thread_id),
            stream_mode="messages",
        ):
            if isinstance(chunk, AIMessageChunk):
                text = _text_of(chunk.content)
                if text:
                    yield {"event": "token", "data": json.dumps({"text": text}, ensure_ascii=False)}
        yield {"event": "done", "data": json.dumps({"thread_id": thread_id}, ensure_ascii=False)}
