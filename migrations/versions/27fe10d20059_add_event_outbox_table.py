"""add event outbox table

Revision ID: 27fe10d20059
Revises: f43c9b1d608e
Create Date: 2026-12-21 23:51:10.754077

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "27fe10d20059"
down_revision: str | Sequence[str] | None = "f43c9b1d608e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "order_event_box",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column(
            "event_type",
            sa.Enum(
                "order.confirmed", name="ck_event_type", native_enum=False, create_constraint=True
            ),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", "event_type", name="uq_order_id_event_type"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("order_event_box")
