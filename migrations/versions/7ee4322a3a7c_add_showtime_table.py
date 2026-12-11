"""add showtime table

Revision ID: 7ee4322a3a7c
Revises: 780adfc20322
Create Date: 2026-12-11 20:29:52.101045

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7ee4322a3a7c"
down_revision: str | Sequence[str] | None = "780adfc20322"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.create_table(
        "showtimes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("film_id", sa.Uuid(), nullable=False),
        sa.Column("hall_id", sa.Uuid(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hall_available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("booking_closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "scheduled",
                "cancelled",
                name="ck_showtimes_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="scheduled",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        postgresql.ExcludeConstraint(
            (sa.column("hall_id"), "="),
            (sa.text("tstzrange(starts_at, hall_available_at, '[)')"), "&&"),
            where=sa.text("status = 'scheduled'"),
            using="gist",
            name="ex_showtimes_hall_overlap",
        ),
        sa.CheckConstraint(
            "(starts_at AT TIME ZONE 'Europe/Moscow')::time >= time '10:00' AND "
            "(hall_available_at AT TIME ZONE 'Europe/Moscow') <= "
            "date_trunc('day', starts_at AT TIME ZONE 'Europe/Moscow')"
            " + interval '1 day'",
            name="ck_showtimes_opening_hours",
        ),
        sa.CheckConstraint(
            "hall_available_at = ends_at + interval '30 minutes'", name="ck_showtimes_cleanup"
        ),
        sa.CheckConstraint("booking_closes_at <= starts_at", name="ck_showtimes_booking_deadline"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_showtimes_positive_duration"),
        sa.ForeignKeyConstraint(["film_id"], ["films.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["hall_id"], ["halls.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("showtimes")
