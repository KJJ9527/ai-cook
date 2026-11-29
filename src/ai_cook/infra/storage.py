"""本地附件存储：上传落盘、路径校验、给模型用的图片 data URL。"""

import base64
import mimetypes
import uuid
from datetime import date
from pathlib import Path

from fastapi import UploadFile

from ai_cook.core.config import Settings

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTS = {".mp4"}
ALLOWED_EXTS = IMAGE_EXTS | VIDEO_EXTS
MEDIA_URL_PREFIX = "/media/"
_CHUNK_SIZE = 1024 * 1024


class UnsupportedFileType(Exception):
    pass


class FileTooLarge(Exception):
    pass


def kind_of(ext: str) -> str | None:
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    return None


def media_root(settings: Settings) -> Path:
    return Path(settings.media_dir).resolve()


def resolve_media_path(settings: Settings, url: str) -> Path | None:
    """只允许访问 media_dir 下的文件，避免路径穿越。"""
    if not url.startswith(MEDIA_URL_PREFIX):
        return None
    root = media_root(settings)
    path = (root / url[len(MEDIA_URL_PREFIX) :]).resolve()
    if root != path and root not in path.parents:
        return None
    return path


def build_attachment(settings: Settings, url: str) -> dict[str, str] | None:
    """把客户端回传的 /media 地址还原成附件描述，文件不存在或类型不支持则返回 None。"""
    path = resolve_media_path(settings, url)
    if path is None or not path.is_file():
        return None
    kind = kind_of(path.suffix.lower())
    if kind is None:
        return None
    return {
        "url": url,
        "kind": kind,
        "filename": path.name,
        "content_type": mimetypes.guess_type(path.name)[0] or "",
    }


def image_data_url(settings: Settings, url: str) -> str | None:
    """视觉模型无法访问 localhost，图片以 base64 data URL 内联发送。"""
    path = resolve_media_path(settings, url)
    if path is None or not path.is_file():
        return None
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


async def save_upload(file: UploadFile, settings: Settings) -> dict[str, object]:
    ext = Path(file.filename or "").suffix.lower()
    kind = kind_of(ext)
    if kind is None:
        raise UnsupportedFileType(ext)

    day = date.today().isoformat()
    folder = media_root(settings) / day
    folder.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    path = folder / stored_name

    limit = settings.max_upload_mb * 1024 * 1024
    size = 0
    try:
        with path.open("wb") as out:
            while chunk := await file.read(_CHUNK_SIZE):
                size += len(chunk)
                if size > limit:
                    raise FileTooLarge
                out.write(chunk)
    except FileTooLarge:
        path.unlink(missing_ok=True)
        raise

    return {
        "url": f"{MEDIA_URL_PREFIX}{day}/{stored_name}",
        "filename": file.filename or stored_name,
        "content_type": file.content_type or mimetypes.guess_type(stored_name)[0] or "",
        "size": size,
        "kind": kind,
    }
