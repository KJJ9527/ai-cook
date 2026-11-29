import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

PHONE_PATTERN = r"^1[3-9]\d{9}$"


def normalize_phone(value: str) -> str:
    """去掉空格、连字符和 +86/86 前缀。"""
    phone = re.sub(r"[\s-]", "", value)
    if phone.startswith("+86"):
        phone = phone[3:]
    elif phone.startswith("86") and len(phone) == 13:
        phone = phone[2:]
    return phone


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000, description="用户输入")
    thread_id: str | None = Field(default=None, description="会话 ID，不传则新建会话")
    attachments: list[str] = Field(
        default_factory=list,
        max_length=9,
        description="先调用上传接口得到的 /media/... 地址，图片会交给视觉模型，视频只存储",
    )


class ChatResponse(BaseModel):
    thread_id: str
    answer: str


class AttachmentOut(BaseModel):
    url: str
    kind: str
    filename: str
    content_type: str = ""


class UploadedFile(BaseModel):
    url: str
    filename: str
    content_type: str
    size: int
    kind: str


class ThreadCreate(BaseModel):
    title: str | None = Field(default=None, max_length=255)


class ThreadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str | None
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    attachments: list[AttachmentOut] = Field(default_factory=list)
    created_at: datetime


class ThreadDetail(ThreadOut):
    messages: list[MessageOut] = Field(default_factory=list)


class RegisterRequest(BaseModel):
    phone: str = Field(pattern=PHONE_PATTERN, description="中国大陆手机号")
    password: str = Field(min_length=8, max_length=128)
    nickname: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = Field(default=None, description="可选，用于通知和找回密码")

    @field_validator("phone", mode="before")
    @classmethod
    def _normalize_phone(cls, value: str) -> str:
        return normalize_phone(value) if isinstance(value, str) else value

    @field_validator("email", mode="before")
    @classmethod
    def _blank_email_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class LoginRequest(BaseModel):
    phone: str = Field(pattern=PHONE_PATTERN)
    password: str

    @field_validator("phone", mode="before")
    @classmethod
    def _normalize_phone(cls, value: str) -> str:
        return normalize_phone(value) if isinstance(value, str) else value


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    phone: str
    email: str | None
    nickname: str | None
    is_active: bool
    created_at: datetime
