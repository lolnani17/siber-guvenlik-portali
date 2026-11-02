from fastapi import APIRouter, Depends

from app.auth.deps import current_user, require_role
from app.auth.schemas import CurrentUser

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=CurrentUser)
def get_me(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    return user


@router.get("/teacher-only", response_model=CurrentUser)
def teacher_only(user: CurrentUser = Depends(require_role("teacher"))) -> CurrentUser:
    return user
