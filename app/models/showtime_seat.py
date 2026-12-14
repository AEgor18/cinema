from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.seat import SeatType


class ShowtimeSeat(Base):
    __tablename__ = "showtime_seats"
    __table_args__ = (
        UniqueConstraint("showtime_id", "seat_id", name="uq_showtime_seats_showtime_seat"),
        UniqueConstraint("id", "showtime_id", name="uq_showtime_seats_id_showtime"),
        CheckConstraint("row_number > 0", name="ck_showtime_seats_row_positive"),
        CheckConstraint("seat_number > 0", name="ck_showtime_seats_seat_positive"),
        CheckConstraint("price_rub >= 1", name="ck_showtime_seats_price_positive"),
        ForeignKeyConstraint(
            ["hold_id", "showtime_id"],
            ["seat_holds.id", "seat_holds.showtime_id"],
            name="fk_showtime_seats_hold_showtime",
            ondelete="RESTRICT",
        ),
    )

    showtime_id: Mapped[UUID] = mapped_column(ForeignKey("showtimes.id", ondelete="RESTRICT"))
    seat_id: Mapped[UUID] = mapped_column(ForeignKey("seats.id", ondelete="RESTRICT"))
    row_number: Mapped[int]
    seat_number: Mapped[int]
    seat_type: Mapped[SeatType] = mapped_column(
        Enum(
            SeatType,
            name="ck_showtime_seats_type",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum: [member.value for member in enum],
        )
    )
    price_rub: Mapped[int]
    hold_id: Mapped[UUID | None] = mapped_column(Uuid)
