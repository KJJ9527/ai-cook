from fastapi import APIRouter, HTTPException, Query, Request, status

from ai_cook.api.deps import CurrentUser, DbSession
from ai_cook.api.response import ApiResponse, ok
from ai_cook.api.schemas import MessageOut, ThreadCreate, ThreadDetail, ThreadOut
from ai_cook.services.errors import ThreadNotOwned, ThreadNotFound
from ai_cook.services.thread_service import (
    create_thread,
    delete_thread,
    get_thread,
    list_messages,
    list_threads,
)

router = APIRouter(prefix="/api/threads", tags=["threads"])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ThreadNotOwned):
        return HTTPException(status.HTTP_403_FORBIDDEN, "无权访问该会话")
    return HTTPException(status.HTTP_404_NOT_FOUND, "会话不存在")


@router.post("", response_model=ApiResponse[ThreadOut])
async def create(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    payload: ThreadCreate | None = None,
) -> dict:
    thread = await create_thread(db, user, payload.title if payload else None)
    return ok(request, ThreadOut.model_validate(thread), message="创建成功")


@router.get("", response_model=ApiResponse[list[ThreadOut]])
async def index(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict:
    threads = await list_threads(db, user, limit, offset)
    return ok(request, [ThreadOut.model_validate(t) for t in threads])


@router.get("/{thread_id}", response_model=ApiResponse[ThreadDetail])
async def detail(thread_id: str, request: Request, user: CurrentUser, db: DbSession) -> dict:
    try:
        thread = await get_thread(db, user, thread_id)
    except (ThreadNotFound, ThreadNotOwned) as exc:
        raise _http_error(exc) from None
    messages = await list_messages(db, thread.id)
    return ok(
        request,
        ThreadDetail(
            id=thread.id,
            title=thread.title,
            created_at=thread.created_at,
            updated_at=thread.updated_at,
            messages=[MessageOut.model_validate(m) for m in messages],
        ),
    )


@router.delete("/{thread_id}", response_model=ApiResponse[None])
async def remove(thread_id: str, request: Request, user: CurrentUser, db: DbSession) -> dict:
    try:
        await delete_thread(db, user, thread_id)
    except (ThreadNotFound, ThreadNotOwned) as exc:
        raise _http_error(exc) from None
    return ok(request, message="会话已删除")
