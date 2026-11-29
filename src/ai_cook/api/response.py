"""统一响应结构：code 与 HTTP 状态码一致，成功统一为 200。"""

from datetime import datetime, timezone
from typing import Any, Generic, TypeVar

from fastapi import Request
from pydantic import BaseModel, Field

T = TypeVar("T")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def request_id_of(request: Request) -> str:
    return getattr(request.state, "request_id", "")


class ApiResponse(BaseModel, Generic[T]):
    code: int = 200
    message: str = "ok"
    data: T | None = None
    request_id: str = ""
    timestamp: str = Field(default_factory=now_iso)


def ok(
    request: Request,
    data: Any = None,
    message: str = "ok",
) -> dict[str, Any]:
    return {
        "code": 200,
        "message": message,
        "data": data,
        "request_id": request_id_of(request),
        "timestamp": now_iso(),
    }


def fail(
    request: Request,
    code: int,
    message: str,
    data: Any = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "data": data,
        "request_id": request_id_of(request),
        "timestamp": now_iso(),
    }
