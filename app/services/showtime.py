from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from app.exceptions import (
    EmptyHall,
    FilmNotFound,
    HallNotFound,
    InvalidShowtimeRange,
    InvalidShowtimeSchedule,
    SeatHoldConflict,
    ShowtimeBookingClosed,
    ShowtimeNotFound,
    ShowtimeSeatIds,
)
from app.models.seat import SeatType
from app.models.seat_hold import SeatHold
from app.models.showtime import Showtime, ShowtimeStatus
from app.models.showtime_seat import ShowtimeSeat
from app.repositories.films import FilmRepository
from app.repositories.hall import HallRepository
from app.repositories.seat import SeatRepository
from app.repositories.seat_hold import SeatHoldRepository
from app.repositories.showtime import ShowtimeRepository
from app.repositories.showtime_seat import ShowtimeSeatRepository
from app.schemas.showtime import ShowtimeCreate


class ShowtimeService:
    def __init__(
        self,
        showtime_repository: ShowtimeRepository,
        film_repository: FilmRepository,
        hall_repository: HallRepository,
        showtime_seat_repository: ShowtimeSeatRepository,
        seat_repository: SeatRepository,
        seat_hold_repository: SeatHoldRepository,
    ) -> None:
        self._showtime_repository = showtime_repository
        self._film_repository = film_repository
        self._hall_repository = hall_repository
        self._showtime_seat_repository = showtime_seat_repository
        self._seat_repository = seat_repository
        self._seat_hold_repository = seat_hold_repository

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

        seats = await self._seat_repository.get_list_active(data.hall_id)

        if not seats:
            raise EmptyHall

        saved_showtime = await self._showtime_repository.add_showtime(showtime)

        showtime_seats = [
            ShowtimeSeat(
                showtime_id=saved_showtime.id,
                seat_id=seat.id,
                row_number=seat.row_number,
                seat_number=seat.seat_number,
                seat_type=seat.seat_type,
                price_rub=data.standard_price_rub
                if seat.seat_type is SeatType.STANDARD
                else data.vip_price_rub,
            )
            for seat in seats
        ]
        await self._showtime_seat_repository.add_many(showtime_seats)

        return saved_showtime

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

    async def get_seats(self, showtime_id: UUID) -> list[ShowtimeSeat]:
        showtime = await self._showtime_repository.get_by_id(showtime_id)

        if showtime is None:
            raise ShowtimeNotFound

        return await self._showtime_seat_repository.get_seats(showtime_id)

    async def lock_seats(self, showtime_id: UUID, seat_ids: list[UUID]) -> list[ShowtimeSeat]:
        seat_ids_set = set(seat_ids)

        if len(seat_ids_set) == 0 or len(seat_ids_set) != len(seat_ids):
            raise ShowtimeSeatIds

        showtime = await self._showtime_repository.get_by_id(showtime_id)

        if showtime is None:
            raise ShowtimeNotFound

        seats = await self._showtime_seat_repository.lock_seats(showtime_id, seat_ids)

        if len(seats) != len(seat_ids_set):
            raise ShowtimeSeatIds

        return seats

    async def hold_seats(
        self,
        *,
        user_id: UUID,
        showtime_id: UUID,
        seat_ids: list[UUID],
    ) -> SeatHold:
        seats = await self.lock_seats(showtime_id, seat_ids)
        hold_ids_set = set()

        for seat in seats:
            hold_ids_set.add(seat.hold_id)

        hold_ids = list(hold_id for hold_id in hold_ids_set if hold_id is not None)

        if len(hold_ids) != 0:
            hold_seats = await self._seat_hold_repository.get_by_ids(hold_ids)
        else:
            hold_seats = {}

        showtime = await self.get_by_id(showtime_id)
        now = datetime.now(UTC)

        if showtime.booking_closes_at <= now or showtime.status == ShowtimeStatus.CANCELLED:
            raise ShowtimeBookingClosed

        for hold in hold_seats.values():
            if hold.expires_at > now:
                raise SeatHoldConflict

        seat_hold = await self._seat_hold_repository.add_hold(
            SeatHold(
                user_id=user_id,
                showtime_id=showtime_id,
                created_at=now,
                expires_at=now + timedelta(minutes=10),
            )
        )

        for seat in seats:
            seat.hold_id = seat_hold.id

        return seat_hold
