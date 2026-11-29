"""认证业务逻辑：注册、校验密码、签发与轮换 token。"""

from dataclasses import dataclass
from datetime import timedelta

import jwt
from anyio import to_thread
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_cook.core.config import Settings, get_settings
from ai_cook.core.security import (
    create_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from ai_cook.infra.models import RefreshToken, User, utcnow
from ai_cook.services.errors import EmailAlreadyExists, PhoneAlreadyExists


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int


class AuthService:
    def __init__(self, db: AsyncSession, settings: Settings | None = None) -> None:
        self._db = db
        self._settings = settings or get_settings()

    async def register(
        self,
        phone: str,
        password: str,
        nickname: str | None = None,
        email: str | None = None,
    ) -> User:
        if await self._db.scalar(select(User.id).where(User.phone == phone)) is not None:
            raise PhoneAlreadyExists(phone)

        email = email.strip().lower() if email else None
        if email is not None:
            if await self._db.scalar(select(User.id).where(User.email == email)) is not None:
                raise EmailAlreadyExists(email)

        user = User(
            phone=phone,
            email=email,
            password_hash=await to_thread.run_sync(hash_password, password),
            nickname=nickname,
        )
        self._db.add(user)
        await self._db.commit()
        await self._db.refresh(user)
        return user

    async def authenticate(self, phone: str, password: str) -> User | None:
        user = await self._db.scalar(select(User).where(User.phone == phone))
        if user is None or not user.is_active:
            return None
        verified = await to_thread.run_sync(verify_password, password, user.password_hash)
        return user if verified else None

    async def issue_tokens(self, user: User) -> TokenPair:
        expires_in = self._settings.access_token_expire_minutes * 60
        access_token = create_token(str(user.id), "access", timedelta(seconds=expires_in), self._settings)
        refresh_ttl = timedelta(days=self._settings.refresh_token_expire_days)
        refresh_token = create_token(str(user.id), "refresh", refresh_ttl, self._settings)

        self._db.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_token(refresh_token),
                expires_at=utcnow() + refresh_ttl,
            )
        )
        await self._db.commit()
        return TokenPair(access_token, refresh_token, expires_in)

    async def refresh(self, refresh_token: str) -> TokenPair | None:
        try:
            payload = decode_token(refresh_token, self._settings)
            user_id = int(payload["sub"])
        except (jwt.PyJWTError, KeyError, TypeError, ValueError):
            return None
        if payload.get("type") != "refresh":
            return None

        row = await self._db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token))
        )
        if row is None or row.revoked_at is not None or row.expires_at < utcnow():
            return None

        user = await self._db.get(User, user_id)
        if user is None or not user.is_active:
            return None

        row.revoked_at = utcnow()
        await self._db.commit()
        return await self.issue_tokens(user)

    async def revoke(self, refresh_token: str) -> None:
        row = await self._db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token))
        )
        if row is not None and row.revoked_at is None:
            row.revoked_at = utcnow()
            await self._db.commit()
