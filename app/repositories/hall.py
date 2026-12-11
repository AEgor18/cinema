from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hall import Hall


class HallRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_active_by_id(self, hall_id: UUID) -> Hall | None:
        stmt = select(Hall).where(Hall.id == hall_id, Hall.is_active.is_(True))
        return await self._session.scalar(stmt)
