from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid7

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    UniqueConstraint,
    Uuid,
    func,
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

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid7)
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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
