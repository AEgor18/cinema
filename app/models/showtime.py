from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid7

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Uuid, func, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class ShowtimeStatus(StrEnum):
    SCHEDULED = "scheduled"
    CANCELLED = "cancelled"


class Showtime(Base):
    __tablename__ = "showtimes"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_showtimes_positive_duration"),
        CheckConstraint(
            "hall_available_at = ends_at + interval '30 minutes'", name="ck_showtimes_cleanup"
        ),
        CheckConstraint("booking_closes_at <= starts_at", name="ck_showtimes_booking_deadline"),
        CheckConstraint(
            "(starts_at AT TIME ZONE 'Europe/Moscow')::time >= time '10:00' AND "
            "(hall_available_at AT TIME ZONE 'Europe/Moscow') <= "
            "date_trunc('day', starts_at AT TIME ZONE 'Europe/Moscow') + interval '1 day'",
            name="ck_showtimes_opening_hours",
        ),
        ExcludeConstraint(
            ("hall_id", "="),
            (func.tstzrange(text("starts_at"), text("hall_available_at"), "[)"), "&&"),
            where=text("status = 'scheduled'"),
            using="gist",
            name="ex_showtimes_hall_overlap",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid7)
    film_id: Mapped[UUID] = mapped_column(ForeignKey("films.id", ondelete="RESTRICT"))
    hall_id: Mapped[UUID] = mapped_column(ForeignKey("halls.id", ondelete="RESTRICT"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    hall_available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    booking_closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[ShowtimeStatus] = mapped_column(
        Enum(
            ShowtimeStatus,
            name="ck_showtimes_status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        server_default=ShowtimeStatus.SCHEDULED.value,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
