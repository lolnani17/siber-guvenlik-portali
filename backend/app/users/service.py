from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import CurrentUser
from app.users.models import User


async def get_or_create_user(session: AsyncSession, identity: CurrentUser) -> User:
    """Return the local profile for a verified identity, creating it once."""
    if not identity.sub.strip():
        raise ValueError("A verified non-empty Keycloak subject is required.")

    statement = (
        insert(User)
        .values(
            keycloak_sub=identity.sub,
            display_name=(identity.username or "Portal user")[:200],
        )
        .on_conflict_do_nothing(index_elements=[User.keycloak_sub])
        .returning(User)
    )
    result = await session.execute(statement)
    user = result.scalar_one_or_none()

    if user is None:
        result = await session.execute(
            select(User).where(User.keycloak_sub == identity.sub)
        )
        user = result.scalar_one()

    await session.commit()
    return user
