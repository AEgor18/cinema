"""add films

Revision ID: eb1d51419b35
Revises: fd8cbfcd1d2d
Create Date: 2026-12-10 22:27:03.123877

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "eb1d51419b35"
down_revision: str | Sequence[str] | None = "fd8cbfcd1d2d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "films",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=True),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("minimum_age", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("poster_object_key", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("duration_minutes > 0", name="duration_movie_positive"),
        sa.CheckConstraint("minimum_age >= 0", name="not_negative_age"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("films")
