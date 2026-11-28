from fastapi import APIRouter

from ai_cook.api.deps import CurrentUser
from ai_cook.api.schemas import UserOut

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserOut)
async def read_me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
