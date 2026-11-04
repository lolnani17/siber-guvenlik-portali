"""Add nullable unique Keycloak subject to users."""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0002_keycloak_sub"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("keycloak_sub", sa.String(length=255), nullable=True))
    op.create_unique_constraint("uq_users_keycloak_sub", "users", ["keycloak_sub"])


def downgrade() -> None:
    op.drop_constraint("uq_users_keycloak_sub", "users", type_="unique")
    op.drop_column("users", "keycloak_sub")
