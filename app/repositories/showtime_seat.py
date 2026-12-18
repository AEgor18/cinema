from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.showtime_seat import ShowtimeSeat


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
