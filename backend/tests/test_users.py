import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.auth.schemas import CurrentUser
from app.users.service import get_or_create_user


class Result:
    def __init__(self, user):
        self.user = user

    def scalar_one_or_none(self):
        return self.user

    def scalar_one(self):
        assert self.user is not None
        return self.user


class FakeSession:
    def __init__(self, *, conflict_user=None):
        self.conflict_user = conflict_user
        self.user = conflict_user
        self.statements = []
        self.commits = 0

    async def execute(self, statement):
        self.statements.append(statement)
        is_insert = hasattr(statement, "_post_values_clause")
        if is_insert:
            if self.user is not None:
                return Result(None)
            params = statement.compile().params
            from app.users.models import User

            self.user = User(
                id=uuid4(),
                keycloak_sub=params["keycloak_sub"],
                display_name=params["display_name"],
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
            return Result(self.user)
        return Result(self.user)

    async def commit(self):
        self.commits += 1


def test_provisioning_is_idempotent_for_same_subject():
    async def run():
        session = FakeSession()
        identity = CurrentUser(sub="kc-123", username="learner", roles=frozenset({"student"}))

        first = await get_or_create_user(session, identity)
        second = await get_or_create_user(session, identity)

        assert first.keycloak_sub == second.keycloak_sub == "kc-123"
        assert first.display_name == second.display_name == "learner"
        assert session.commits == 2

    asyncio.run(run())


def test_conflict_reads_existing_user_without_failed_transaction():
    async def run():
        from app.users.models import User

        existing = User(
            id=uuid4(),
            keycloak_sub="kc-123",
            display_name="Original Name",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        session = FakeSession(conflict_user=existing)

        user = await get_or_create_user(
            session,
            CurrentUser(sub="kc-123", username="Changed Name", roles=frozenset({"admin"})),
        )

        sql = str(session.statements[0].compile(dialect=postgresql.dialect()))
        assert "ON CONFLICT (keycloak_sub) DO NOTHING" in sql
        assert user is existing
        assert user.display_name == "Original Name"
        assert session.commits == 1

    asyncio.run(run())


def test_provisioning_requires_non_empty_subject():
    async def run():
        session = FakeSession()

        with pytest.raises(ValueError, match="non-empty Keycloak subject"):
            await get_or_create_user(session, CurrentUser(sub="", username="name"))

        assert session.statements == []

    asyncio.run(run())
