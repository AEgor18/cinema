"""add showtimeseat model

Revision ID: d1ed5387b745
Revises: 7ee4322a3a7c
Create Date: 2026-12-12 15:41:11.053716

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d1ed5387b745"
down_revision: str | Sequence[str] | None = "7ee4322a3a7c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "showtime_seats",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("showtime_id", sa.Uuid(), nullable=False),
        sa.Column("seat_id", sa.Uuid(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("seat_number", sa.Integer(), nullable=False),
        sa.Column(
            "seat_type",
            sa.Enum(
                "standard",
                "vip",
                name="ck_showtime_seats_type",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("price_minor", sa.Integer(), nullable=False),
        sa.CheckConstraint("price_minor >= 0", name="ck_showtime_seats_price_nonnegative"),
        sa.CheckConstraint("row_number > 0", name="ck_showtime_seats_row_positive"),
        sa.CheckConstraint("seat_number > 0", name="ck_showtime_seats_seat_positive"),
        sa.ForeignKeyConstraint(["seat_id"], ["seats.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["showtime_id"], ["showtimes.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("showtime_id", "seat_id", name="uq_showtime_seats_showtime_seat"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("showtime_seats")
