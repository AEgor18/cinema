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

    async def get_orders(self, user_id: UUID, limit: int, offset: int) -> list[Order]:
        stmt = (
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc(), Order.id.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.scalars(stmt)

        return list(result)

    async def get_order_by_id(self, user_id: UUID, order_id: UUID) -> Order | None:
        stmt = select(Order).where(Order.id == order_id, Order.user_id == user_id)

        return await self._session.scalar(stmt)
