from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status

from ai_cook.api.deps import CurrentUser
from ai_cook.api.response import ApiResponse, ok
from ai_cook.api.schemas import UploadedFile
from ai_cook.core.config import get_settings
from ai_cook.infra.storage import FileTooLarge, UnsupportedFileType, save_upload

router = APIRouter(prefix="/api/files", tags=["files"])


@router.post("", response_model=ApiResponse[UploadedFile])
async def upload(
    request: Request, user: CurrentUser, file: UploadFile = File(description="图片或视频文件")
) -> dict:
    settings = get_settings()
    try:
        info = await save_upload(file, settings)
    except UnsupportedFileType:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "仅支持 jpg / png / webp 图片和 mp4 视频"
        ) from None
    except FileTooLarge:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"文件不能超过 {settings.max_upload_mb} MB"
        ) from None
    return ok(request, UploadedFile(**info), message="上传成功")
