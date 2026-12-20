from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class SeatHoldRequest(Base):
    __tablename__ = "seat_hold_requests"
    __table_args__ = (
        UniqueConstraint("user_id", "key", name="uq_seat_hold_requests_user_key"),
        CheckConstraint("char_length(key) > 0", name="ck_seat_hold_requests_key_nonempty"),
        CheckConstraint("cardinality(seat_ids) > 0", name="ck_seat_hold_requests_seats_nonempty"),
        ForeignKeyConstraint(
            ["hold_id", "showtime_id"],
            ["seat_holds.id", "seat_holds.showtime_id"],
            name="fk_seat_hold_requests_hold_showtime",
            ondelete="RESTRICT",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    key: Mapped[str] = mapped_column(String(128))
    showtime_id: Mapped[UUID] = mapped_column(ForeignKey("showtimes.id", ondelete="RESTRICT"))
    seat_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid()))
    hold_id: Mapped[UUID | None] = mapped_column(Uuid())
