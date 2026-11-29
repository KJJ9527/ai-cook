from fastapi import APIRouter, HTTPException, Request, status

from ai_cook.api.deps import DbSession
from ai_cook.api.response import ApiResponse, ok
from ai_cook.api.schemas import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from ai_cook.services.auth_service import AuthService, TokenPair
from ai_cook.services.errors import EmailAlreadyExists, PhoneAlreadyExists

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _token_response(pair: TokenPair) -> TokenResponse:
    return TokenResponse(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        expires_in=pair.expires_in,
    )


@router.post("/register", response_model=ApiResponse[UserOut])
async def register(payload: RegisterRequest, request: Request, db: DbSession) -> dict:
    try:
        user = await AuthService(db).register(
            payload.phone, payload.password, payload.nickname, payload.email
        )
    except PhoneAlreadyExists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该手机号已注册") from None
    except EmailAlreadyExists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该邮箱已被使用") from None
    return ok(request, UserOut.model_validate(user), message="注册成功")


@router.post("/login", response_model=ApiResponse[TokenResponse])
async def login(payload: LoginRequest, request: Request, db: DbSession) -> dict:
    service = AuthService(db)
    user = await service.authenticate(payload.phone, payload.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="手机号或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return ok(request, _token_response(await service.issue_tokens(user)), message="登录成功")


@router.post("/refresh", response_model=ApiResponse[TokenResponse])
async def refresh(payload: RefreshRequest, request: Request, db: DbSession) -> dict:
    pair = await AuthService(db).refresh(payload.refresh_token)
    if pair is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="refresh token 无效或已过期",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return ok(request, _token_response(pair), message="刷新成功")


@router.post("/logout", response_model=ApiResponse[None])
async def logout(payload: RefreshRequest, request: Request, db: DbSession) -> dict:
    await AuthService(db).revoke(payload.refresh_token)
    return ok(request, message="已退出登录")
