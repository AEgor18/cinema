"""Add idempotency records for seat holds."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f43c9b1d608e"
down_revision = "c7e24d91a630"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "seat_hold_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("showtime_id", sa.Uuid(), nullable=False),
        sa.Column("seat_ids", postgresql.ARRAY(sa.Uuid()), nullable=False),
        sa.Column("hold_id", sa.Uuid(), nullable=True),
        sa.UniqueConstraint("user_id", "key", name="uq_seat_hold_requests_user_key"),
        sa.CheckConstraint("char_length(key) > 0", name="ck_seat_hold_requests_key_nonempty"),
        sa.CheckConstraint(
            "cardinality(seat_ids) > 0", name="ck_seat_hold_requests_seats_nonempty"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["showtime_id"], ["showtimes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["hold_id", "showtime_id"],
            ["seat_holds.id", "seat_holds.showtime_id"],
            name="fk_seat_hold_requests_hold_showtime",
            ondelete="RESTRICT",
        ),
    )


def downgrade() -> None:
    op.drop_table("seat_hold_requests")
