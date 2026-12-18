from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import Order


class OrderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_order(self, order: Order) -> Order:
        self._session.add(order)
        await self._session.flush()

        return order

    async def get_by_hold_id(self, hold_id: UUID) -> Order | None:
        stmt = select(Order).where(Order.hold_id == hold_id)

        return await self._session.scalar(stmt)
