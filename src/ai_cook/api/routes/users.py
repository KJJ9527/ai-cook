from fastapi import APIRouter, Request

from ai_cook.api.deps import CurrentUser
from ai_cook.api.response import ApiResponse, ok
from ai_cook.api.schemas import UserOut

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=ApiResponse[UserOut])
async def read_me(user: CurrentUser, request: Request) -> dict:
    return ok(request, UserOut.model_validate(user))
