"""add outbox claim fields

Revision ID: 901d020df91d
Revises: b0ff693bcccc
Create Date: 2026-12-06 18:43:32.992116

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "901d020df91d"
down_revision: str | Sequence[str] | None = "b0ff693bcccc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "email_verification_outbox", sa.Column("reservation_id", sa.Uuid(), nullable=True)
    )
    op.add_column(
        "email_verification_outbox",
        sa.Column("reserved_until", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("email_verification_outbox", "reserved_until")
    op.drop_column("email_verification_outbox", "reservation_id")
