"""Add creation time to showtime seats."""

import sqlalchemy as sa
from alembic import op

revision = "a8c42b6d391e"
down_revision = "0797c57f4ad8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "showtime_seats",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("""
        UPDATE showtime_seats AS seat
        SET created_at = showtime.created_at
        FROM showtimes AS showtime
        WHERE seat.showtime_id = showtime.id
    """)
    op.alter_column("showtime_seats", "created_at", nullable=False, server_default=sa.text("now()"))


def downgrade() -> None:
    op.drop_column("showtime_seats", "created_at")
