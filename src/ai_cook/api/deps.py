"""FastAPI 依赖：数据库会话与当前登录用户。"""

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from ai_cook.core.security import decode_token
from ai_cook.infra.db import get_session
from ai_cook.infra.models import User

bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[AsyncSession, Depends(get_session)]


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    if credentials is None:
        raise _unauthorized("缺少 Bearer Token")

    try:
        payload = decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Token 已过期") from None
    except jwt.PyJWTError:
        raise _unauthorized("Token 无效") from None

    if payload.get("type") != "access":
        raise _unauthorized("Token 类型不正确")

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise _unauthorized("Token 内容不合法") from None

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized("用户不存在或已停用")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
