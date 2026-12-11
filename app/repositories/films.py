from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.film import Film


class FilmRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, film_id: UUID) -> Film | None:
        stmt = select(Film).where(Film.id == film_id)
        result = await self._session.scalar(stmt)

        return result

    async def get_active_by_id(self, film_id: UUID) -> Film | None:
        stmt = select(Film).where(Film.id == film_id, Film.is_active.is_(True))
        result = await self._session.scalar(stmt)

        return result

    async def list_active(self, limit: int, offset: int) -> list[Film]:
        stmt = (
            select(Film)
            .where(Film.is_active.is_(True))
            .order_by(Film.title, Film.id)
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.scalars(stmt)

        return list(result)
