from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.db.session import get_db_session
from app.users.schemas import UserProfile
from app.users.service import get_or_create_user

router = APIRouter(tags=["users"])


@router.get("/me", response_model=UserProfile)
async def get_my_profile(
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> UserProfile:
    user = await get_or_create_user(session, identity)
    return UserProfile(
        id=user.id,
        display_name=user.display_name,
        created_at=user.created_at,
        roles=identity.roles,
    )
