from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.seat_hold import SeatHold


class SeatHoldRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_ids(self, hold_ids: list[UUID]) -> dict[UUID, SeatHold]:
        stmt = select(SeatHold).where(SeatHold.id.in_(hold_ids)).order_by(SeatHold.id)
        result = await self._session.scalars(stmt)

        return {hold.id: hold for hold in result}

    async def add_hold(self, hold: SeatHold) -> SeatHold:
        self._session.add(hold)
        await self._session.flush()

        return hold

    async def get_by_id_for_update(self, hold_id: UUID) -> SeatHold | None:
        stmt = select(SeatHold).where(SeatHold.id == hold_id).with_for_update()

        return await self._session.scalar(stmt)

    async def get_by_id(self, user_id: UUID, hold_id: UUID) -> SeatHold | None:
        stmt = select(SeatHold).where(SeatHold.user_id == user_id, SeatHold.id == hold_id)

        return await self._session.scalar(stmt)
