from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from app.exceptions import (
    FilmNotFound,
    HallNotFound,
    InvalidShowtimeRange,
    InvalidShowtimeSchedule,
    ShowtimeNotFound,
)
from app.models.showtime import Showtime
from app.repositories.films import FilmRepository
from app.repositories.hall import HallRepository
from app.repositories.showtime import ShowtimeRepository
from app.schemas.showtime import ShowtimeCreate


class ShowtimeService:
    def __init__(
        self,
        showtime_repository: ShowtimeRepository,
        film_repository: FilmRepository,
        hall_repository: HallRepository,
    ) -> None:
        self._showtime_repository = showtime_repository
        self._film_repository = film_repository
        self._hall_repository = hall_repository

    async def create(self, data: ShowtimeCreate) -> Showtime:
        film = await self._film_repository.get_active_by_id(data.film_id)

        if film is None:
            raise FilmNotFound

        hall = await self._hall_repository.get_active_by_id(data.hall_id)

        if hall is None:
            raise HallNotFound

        local_start = data.starts_at.astimezone(ZoneInfo("Europe/Moscow"))
        local_end = local_start + timedelta(minutes=film.duration_minutes)
        hall_available_at = local_end + timedelta(minutes=30)

        opening = local_start.replace(hour=10, minute=0, second=0, microsecond=0)
        closing = local_start.replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        ) + timedelta(days=1)

        if local_start < opening or hall_available_at > closing:
            raise InvalidShowtimeSchedule

        if data.booking_closes_at > data.starts_at:
            raise InvalidShowtimeSchedule

        showtime = Showtime(
            film_id=data.film_id,
            hall_id=data.hall_id,
            starts_at=data.starts_at,
            ends_at=local_end,
            hall_available_at=hall_available_at,
            booking_closes_at=data.booking_closes_at,
        )

        return await self._showtime_repository.add_showtime(showtime)

    async def get_by_id(self, showtime_id: UUID) -> Showtime:
        showtime = await self._showtime_repository.get_by_id(showtime_id)

        if showtime is None:
            raise ShowtimeNotFound

        return showtime

    async def get_showtimes(
        self, film_id: UUID, start_time: datetime | None = None, end_time: datetime | None = None
    ) -> list[Showtime]:
        film = await self._film_repository.get_active_by_id(film_id)

        if film is None:
            raise FilmNotFound

        if start_time is not None and end_time is not None and start_time >= end_time:
            raise InvalidShowtimeRange

        return await self._showtime_repository.get_showtimes_by_film(film_id, start_time, end_time)
