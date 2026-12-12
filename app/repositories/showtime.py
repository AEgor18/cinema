from datetime import datetime
from uuid import UUID

from asyncpg import ExclusionViolationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ShowtimeOverlap
from app.models.showtime import Showtime, ShowtimeStatus


class ShowtimeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_showtime(self, showtime: Showtime) -> Showtime:
        self._session.add(showtime)

        try:
            await self._session.flush()
        except IntegrityError as exc:
            error = exc.driver_exception
            if (
                isinstance(error, ExclusionViolationError)
                and error.constraint_name == "ex_showtimes_hall_overlap"
            ):
                raise ShowtimeOverlap from exc
            raise

        return showtime

    async def get_by_id(self, showtime_id: UUID) -> Showtime | None:
        stmt = select(Showtime).where(Showtime.id == showtime_id)
        return await self._session.scalar(stmt)

    async def get_showtimes_by_film(
        self, film_id: UUID, start_time: datetime | None = None, end_time: datetime | None = None
    ) -> list[Showtime]:
        stmt = (
            select(Showtime)
            .where(
                Showtime.film_id == film_id,
                Showtime.status == ShowtimeStatus.SCHEDULED,
            )
            .order_by(Showtime.starts_at, Showtime.id)
        )

        if start_time is not None:
            stmt = stmt.where(Showtime.starts_at >= start_time)

        if end_time is not None:
            stmt = stmt.where(
                Showtime.ends_at <= end_time,
            )

        result = await self._session.scalars(stmt)

        return list(result)
