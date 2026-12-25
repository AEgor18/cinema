from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order_event_outbox import OrderEventBox, OrderEventBoxType


class OrderEventOutboxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_order_confirmed(self, order_id: UUID) -> None:
        self._session.add(
            OrderEventBox(order_id=order_id, event_type=OrderEventBoxType.ORDER_CONFIRMED)
        )

    async def lock_next_unpublished(self) -> OrderEventBox | None:
        stmt = (
            select(OrderEventBox)
            .where(OrderEventBox.published_at.is_(None))
            .order_by(OrderEventBox.created_at, OrderEventBox.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        )

        return await self._session.scalar(stmt)

    async def mark_published(self, *, event_id: UUID, published_at: datetime) -> None:
        stmt = (
            update(OrderEventBox)
            .where(OrderEventBox.id == event_id)
            .values(published_at=published_at)
        )
        await self._session.execute(stmt)
