"""会话归属与查询：保证用户只能读写自己的 thread。"""

from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_cook.infra.models import ChatThread, Message, User
from ai_cook.services.errors import ThreadNotFound, ThreadNotOwned


async def create_thread(db: AsyncSession, user: User, title: str | None = None) -> ChatThread:
    thread = ChatThread(id=uuid4().hex, user_id=user.id, title=title)
    db.add(thread)
    await db.commit()
    return thread


async def get_thread(db: AsyncSession, user: User, thread_id: str) -> ChatThread:
    thread = await db.get(ChatThread, thread_id)
    if thread is None:
        raise ThreadNotFound(thread_id)
    if thread.user_id != user.id:
        raise ThreadNotOwned(thread_id)
    return thread


async def resolve_thread(db: AsyncSession, user: User, thread_id: str | None) -> ChatThread:
    if thread_id is None:
        return await create_thread(db, user)
    return await get_thread(db, user, thread_id)


async def list_threads(
    db: AsyncSession, user: User, limit: int = 50, offset: int = 0
) -> list[ChatThread]:
    result = await db.execute(
        select(ChatThread)
        .where(ChatThread.user_id == user.id)
        .order_by(ChatThread.updated_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(result.scalars())


async def list_messages(db: AsyncSession, thread_id: str) -> list[Message]:
    result = await db.execute(
        select(Message).where(Message.thread_id == thread_id).order_by(Message.id)
    )
    return list(result.scalars())


async def delete_thread(db: AsyncSession, user: User, thread_id: str) -> None:
    thread = await get_thread(db, user, thread_id)
    await db.execute(delete(Message).where(Message.thread_id == thread.id))
    await db.delete(thread)
    await db.commit()
