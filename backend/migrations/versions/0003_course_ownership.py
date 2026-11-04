"""Add optional course ownership while preserving existing courses."""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0003_course_owner"
down_revision: str | None = "0002_keycloak_sub"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("courses", sa.Column("owner_user_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_courses_owner_user_id_users",
        "courses",
        "users",
        ["owner_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_courses_owner_user_id", "courses", ["owner_user_id"])


def downgrade() -> None:
    op.drop_index("ix_courses_owner_user_id", table_name="courses")
    op.drop_constraint("fk_courses_owner_user_id_users", "courses", type_="foreignkey")
    op.drop_column("courses", "owner_user_id")
