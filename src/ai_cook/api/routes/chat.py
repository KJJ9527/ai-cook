from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ai_cook.api.deps import CurrentUser, DbSession
from ai_cook.api.response import ApiResponse, ok
from ai_cook.api.schemas import ChatRequest, ChatResponse
from ai_cook.core.config import get_settings
from ai_cook.infra.models import ChatThread, User
from ai_cook.infra.storage import build_attachment
from ai_cook.services.chat_service import ChatService
from ai_cook.services.errors import ThreadNotFound, ThreadNotOwned
from ai_cook.services.thread_service import resolve_thread

router = APIRouter(prefix="/api/chat", tags=["chat"])


async def _thread_for(db: AsyncSession, user: User, thread_id: str | None) -> ChatThread:
    try:
        return await resolve_thread(db, user, thread_id)
    except ThreadNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "会话不存在") from None
    except ThreadNotOwned:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "无权访问该会话") from None


def _attachments(urls: list[str]) -> list[dict[str, str]]:
    settings = get_settings()
    result: list[dict[str, str]] = []
    for url in urls:
        attachment = build_attachment(settings, url)
        if attachment is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"附件不可用：{url}")
        result.append(attachment)
    return result


@router.post("", response_model=ApiResponse[ChatResponse])
async def chat(payload: ChatRequest, request: Request, user: CurrentUser, db: DbSession) -> dict:
    service: ChatService = request.app.state.chat_service
    thread = await _thread_for(db, user, payload.thread_id)
    answer = await service.answer(db, thread, payload.message, _attachments(payload.attachments))
    return ok(request, ChatResponse(thread_id=thread.id, answer=answer))


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest, request: Request, user: CurrentUser, db: DbSession
) -> StreamingResponse:
    service: ChatService = request.app.state.chat_service
    thread = await _thread_for(db, user, payload.thread_id)
    attachments = _attachments(payload.attachments)

    async def event_source() -> AsyncIterator[str]:
        async for event in service.stream(db, thread, payload.message, attachments):
            yield f"event: {event['event']}\ndata: {event['data']}\n\n"

    return StreamingResponse(
        event_source(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
