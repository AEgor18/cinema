from uuid import UUID

from sqlalchemy import ForeignKey, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("hold_id", name="uq_orders_hold_id"),
        UniqueConstraint("id", "showtime_id", name="uq_orders_id_showtime"),
        ForeignKeyConstraint(
            ["hold_id", "showtime_id"],
            ["seat_holds.id", "seat_holds.showtime_id"],
            name="fk_orders_hold_showtime",
            ondelete="RESTRICT",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    showtime_id: Mapped[UUID] = mapped_column(ForeignKey("showtimes.id", ondelete="RESTRICT"))
    hold_id: Mapped[UUID]
