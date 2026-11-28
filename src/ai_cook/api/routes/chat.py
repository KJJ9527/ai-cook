from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ai_cook.api.deps import CurrentUser, DbSession
from ai_cook.api.schemas import ChatRequest, ChatResponse
from ai_cook.infra.models import User
from ai_cook.services.chat_service import ChatService
from ai_cook.services.errors import ThreadNotFound, ThreadNotOwned
from ai_cook.services.thread_service import resolve_thread

router = APIRouter(prefix="/api/chat", tags=["chat"])


async def _thread_id_for(db: AsyncSession, user: User, thread_id: str | None) -> str:
    try:
        return await resolve_thread(db, user, thread_id)
    except ThreadNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "会话不存在") from None
    except ThreadNotOwned:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "无权访问该会话") from None


@router.post("", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request, user: CurrentUser, db: DbSession) -> ChatResponse:
    service: ChatService = request.app.state.chat_service
    thread_id = await _thread_id_for(db, user, payload.thread_id)
    answer = await service.answer(payload.message, thread_id)
    return ChatResponse(thread_id=thread_id, answer=answer)


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest, request: Request, user: CurrentUser, db: DbSession
) -> StreamingResponse:
    service: ChatService = request.app.state.chat_service
    thread_id = await _thread_id_for(db, user, payload.thread_id)

    async def event_source() -> AsyncIterator[str]:
        async for event in service.stream(payload.message, thread_id):
            yield f"event: {event['event']}\ndata: {event['data']}\n\n"

    return StreamingResponse(
        event_source(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
