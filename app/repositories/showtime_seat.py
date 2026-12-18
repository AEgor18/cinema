from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.seat_hold import SeatHold
from app.models.showtime import Showtime, ShowtimeStatus
from app.models.showtime_seat import ShowtimeSeat
from app.models.ticket import Ticket


class ShowtimeSeatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_many(self, seats: list[ShowtimeSeat]) -> None:
        self._session.add_all(seats)
        await self._session.flush()

    async def get_seats(self, showtime_id: UUID) -> list[ShowtimeSeat]:
        stmt = (
            select(ShowtimeSeat)
            .where(ShowtimeSeat.showtime_id == showtime_id)
            .order_by(ShowtimeSeat.row_number, ShowtimeSeat.seat_number)
        )
        result = await self._session.scalars(stmt)

        return list(result)

    async def lock_seats(self, showtime_id: UUID, seat_ids: list[UUID]) -> list[ShowtimeSeat]:
        stmt = (
            select(ShowtimeSeat)
            .where(ShowtimeSeat.showtime_id == showtime_id, ShowtimeSeat.id.in_(seat_ids))
            .order_by(ShowtimeSeat.id)
            .with_for_update()
        )
        result = await self._session.scalars(stmt)

        return list(result)

    async def lock_by_hold_id(self, showtime_id: UUID, hold_id: UUID) -> list[ShowtimeSeat]:
        stmt = (
            select(ShowtimeSeat)
            .where(ShowtimeSeat.showtime_id == showtime_id, ShowtimeSeat.hold_id == hold_id)
            .order_by(ShowtimeSeat.id)
            .with_for_update()
        )
        result = await self._session.scalars(stmt)

        return list(result)

    async def get_seats_with_availability(
        self, showtime_id: UUID, now: datetime
    ) -> list[tuple[ShowtimeSeat, bool]]:
        is_bought = select(Ticket.id).where(Ticket.showtime_seat_id == ShowtimeSeat.id).exists()

        is_available = and_(
            Showtime.status == ShowtimeStatus.SCHEDULED,
            Showtime.booking_closes_at > now,
            or_(SeatHold.id.is_(None), SeatHold.expires_at <= now),
            ~is_bought,
        )

        stmt = (
            select(ShowtimeSeat, is_available.label("is_available"))
            .where(ShowtimeSeat.showtime_id == showtime_id)
            .join(Showtime, Showtime.id == ShowtimeSeat.showtime_id)
            .outerjoin(SeatHold, SeatHold.id == ShowtimeSeat.hold_id)
            .order_by(ShowtimeSeat.row_number, ShowtimeSeat.seat_number)
        )

        result = await self._session.execute(stmt)
        return list((seat, available) for seat, available in result)
