from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.seat import Seat


class SeatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_list_active(self, hall_id: UUID) -> list[Seat]:
        stmt = (
            select(Seat)
            .where(Seat.hall_id == hall_id, Seat.is_active.is_(True))
            .order_by(Seat.row_number, Seat.seat_number)
        )
        result = await self._session.scalars(stmt)

        return list(result)
