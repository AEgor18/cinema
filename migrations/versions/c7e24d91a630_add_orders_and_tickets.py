"""Add orders and tickets."""

import sqlalchemy as sa
from alembic import op

revision = "c7e24d91a630"
down_revision = "a8c42b6d391e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_showtime_seats_id_showtime", "showtime_seats", ["id", "showtime_id"]
    )
    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("showtime_id", sa.Uuid(), nullable=False),
        sa.Column("hold_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["showtime_id"], ["showtimes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["hold_id", "showtime_id"],
            ["seat_holds.id", "seat_holds.showtime_id"],
            name="fk_orders_hold_showtime",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("hold_id", name="uq_orders_hold_id"),
        sa.UniqueConstraint("id", "showtime_id", name="uq_orders_id_showtime"),
    )
    op.create_table(
        "tickets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("showtime_seat_id", sa.Uuid(), nullable=False),
        sa.Column("showtime_id", sa.Uuid(), nullable=False),
        sa.Column("price_rub", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id", "showtime_id"],
            ["orders.id", "orders.showtime_id"],
            name="fk_tickets_order_showtime",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["showtime_seat_id", "showtime_id"],
            ["showtime_seats.id", "showtime_seats.showtime_id"],
            name="fk_tickets_seat_showtime",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("showtime_seat_id", name="uq_tickets_showtime_seat_id"),
        sa.CheckConstraint("price_rub >= 1", name="ck_tickets_price_positive"),
    )
    op.create_index("ix_tickets_order_id", "tickets", ["order_id"])


def downgrade() -> None:
    op.drop_table("tickets")
    op.drop_table("orders")
    op.drop_constraint("uq_showtime_seats_id_showtime", "showtime_seats", type_="unique")
