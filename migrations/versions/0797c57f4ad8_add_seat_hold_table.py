"""add seat_hold table

Revision ID: 0797c57f4ad8
Revises: b2d8145bac30
Create Date: 2026-12-12 20:47:16.666409

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0797c57f4ad8"
down_revision: str | Sequence[str] | None = "b2d8145bac30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "seat_holds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("showtime_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expires_at > created_at", name="ck_seat_holds_expires_after_creation"),
        sa.ForeignKeyConstraint(["showtime_id"], ["showtimes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "showtime_id", name="uq_seat_holds_id_showtime"),
    )
    op.add_column("showtime_seats", sa.Column("hold_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_showtime_seats_hold_showtime",
        "showtime_seats",
        "seat_holds",
        ["hold_id", "showtime_id"],
        ["id", "showtime_id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_showtime_seats_hold_showtime", "showtime_seats", type_="foreignkey")
    op.drop_column("showtime_seats", "hold_id")
    op.drop_table("seat_holds")
