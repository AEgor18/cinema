from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class SeatType(StrEnum):
    STANDARD = "standard"
    VIP = "vip"


class Seat(Base):
    __tablename__ = "seats"

    __table_args__ = (
        CheckConstraint("row_number > 0", name="row_number_positive"),
        CheckConstraint("seat_number > 0", name="seat_number_positive"),
        UniqueConstraint(
            "hall_id",
            "row_number",
            "seat_number",
            name="uq_seats_hall_row_number",
        ),
    )

    hall_id: Mapped[UUID] = mapped_column(ForeignKey("halls.id", ondelete="RESTRICT"))
    row_number: Mapped[int]
    seat_number: Mapped[int]
    seat_type: Mapped[SeatType] = mapped_column(
        Enum(
            SeatType,
            name="ck_seats_type",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum: [member.value for member in enum],
        )
    )
    is_active: Mapped[bool] = mapped_column(server_default="True")
