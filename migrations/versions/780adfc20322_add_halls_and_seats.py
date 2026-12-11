"""add halls and seats

Revision ID: 780adfc20322
Revises: eb1d51419b35
Create Date: 2026-12-11 15:19:56.135824

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "780adfc20322"
down_revision: str | Sequence[str] | None = "eb1d51419b35"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "halls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="True", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "seats",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hall_id", sa.Uuid(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("seat_number", sa.Integer(), nullable=False),
        sa.Column(
            "seat_type",
            sa.Enum(
                "standard", "vip", name="ck_seats_type", native_enum=False, create_constraint=True
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default="True", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("row_number > 0", name="row_number_positive"),
        sa.CheckConstraint("seat_number > 0", name="seat_number_positive"),
        sa.ForeignKeyConstraint(["hall_id"], ["halls.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "hall_id", "row_number", "seat_number", name="uq_seats_hall_row_number"
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("seats")
    op.drop_table("halls")
