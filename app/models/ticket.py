from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, UniqueConstraint
from sqlalchemy.orm import Mapped

from app.core.db import Base


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        UniqueConstraint("showtime_seat_id", name="uq_tickets_showtime_seat_id"),
        CheckConstraint("price_rub >= 1", name="ck_tickets_price_positive"),
        Index("ix_tickets_order_id", "order_id"),
        ForeignKeyConstraint(
            ["order_id", "showtime_id"],
            ["orders.id", "orders.showtime_id"],
            name="fk_tickets_order_showtime",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["showtime_seat_id", "showtime_id"],
            ["showtime_seats.id", "showtime_seats.showtime_id"],
            name="fk_tickets_seat_showtime",
            ondelete="RESTRICT",
        ),
    )

    order_id: Mapped[UUID]
    showtime_seat_id: Mapped[UUID]
    showtime_id: Mapped[UUID]
    price_rub: Mapped[int]
