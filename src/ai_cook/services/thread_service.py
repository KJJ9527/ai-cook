"""会话归属：保证用户只能读写自己的 thread。"""

from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from ai_cook.infra.models import ChatThread, User
from ai_cook.services.errors import ThreadNotFound, ThreadNotOwned


async def resolve_thread(db: AsyncSession, user: User, thread_id: str | None) -> str:
    if thread_id is None:
        thread = ChatThread(id=uuid4().hex, user_id=user.id)
        db.add(thread)
        await db.commit()
        return thread.id

    thread = await db.get(ChatThread, thread_id)
    if thread is None:
        raise ThreadNotFound(thread_id)
    if thread.user_id != user.id:
        raise ThreadNotOwned(thread_id)
    return thread.id
