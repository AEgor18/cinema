import asyncio
from datetime import UTC, date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.exceptions import (
    AgeConflict,
    EmptyHall,
    FilmNotFound,
    HallNotFound,
    InvalidShowtimeSchedule,
    ShowtimeOverlap,
)
from app.models.seat import SeatType
from app.schemas.showtime import ShowtimeCreate
from app.services.showtime import ShowtimeService

MOSCOW = timezone(timedelta(hours=3))


def test_age_check_uses_moscow_date_at_midnight(setup_service):
    service, _, films, _ = setup_service
    films.get_by_id = AsyncMock(return_value=SimpleNamespace(minimum_age=18))
    film_id = uuid4()
    birth_date = date(2012, 1, 2)
    midnight_in_moscow = datetime(2030, 1, 1, 21, tzinfo=UTC)

    with pytest.raises(AgeConflict):
        asyncio.run(
            service.check_age(film_id, birth_date, midnight_in_moscow - timedelta(seconds=1))
        )
    asyncio.run(service.check_age(film_id, birth_date, midnight_in_moscow))


@pytest.fixture
def setup_service():
    films = SimpleNamespace(
        get_active_by_id=AsyncMock(return_value=SimpleNamespace(duration_minutes=120))
    )
    halls = SimpleNamespace(get_active_by_id=AsyncMock(return_value=SimpleNamespace()))

    async def save(item):
        item.id = uuid4()
        return item

    shows = SimpleNamespace(add_showtime=AsyncMock(side_effect=save))
    shows.snapshots = SimpleNamespace(add_many=AsyncMock())
    shows.seats = SimpleNamespace(
        get_list_active=AsyncMock(
            return_value=[
                SimpleNamespace(id=uuid4(), row_number=1, seat_number=number, seat_type=kind)
                for number, kind in enumerate(SeatType, start=1)
            ]
        )
    )
    service = ShowtimeService(
        shows,
        films,
        halls,
        shows.snapshots,
        shows.seats,
        SimpleNamespace(),
        SimpleNamespace(),
        SimpleNamespace(),
        SimpleNamespace(),
        order_event_box=SimpleNamespace(),
    )
    return service, shows, films, halls


def data(hour=10, minute=0, deadline_delta=0, utc=False):
    start = datetime(2030, 1, 1, hour, minute, tzinfo=MOSCOW)
    if utc:
        start = start.astimezone(UTC)
    return ShowtimeCreate(
        standard_price_rub=300,
        vip_price_rub=500,
        film_id=uuid4(),
        hall_id=uuid4(),
        starts_at=start,
        booking_closes_at=start + timedelta(minutes=deadline_delta),
    )


@pytest.mark.parametrize(
    "hour,minute,utc", [(10, 0, False), (21, 30, False), (10, 0, True), (21, 30, True)]
)
@pytest.mark.parametrize("deadline_delta", [0, -15])
def test_create_calculates_times_and_accepts_boundaries(
    setup_service, hour, minute, utc, deadline_delta
):
    service, shows, films, halls = setup_service
    request = data(hour, minute, deadline_delta, utc)
    result = asyncio.run(service.create(request))
    assert result.film_id == request.film_id
    assert result.hall_id == request.hall_id
    assert result.starts_at == request.starts_at
    assert result.ends_at == request.starts_at + timedelta(hours=2)
    assert result.hall_available_at == request.starts_at + timedelta(hours=2, minutes=30)
    assert result.booking_closes_at == request.booking_closes_at
    shows.add_showtime.assert_awaited_once_with(result)
    films.get_active_by_id.assert_awaited_once_with(request.film_id)
    halls.get_active_by_id.assert_awaited_once_with(request.hall_id)


@pytest.mark.parametrize(
    "hour,minute,deadline_delta", [(9, 59, 0), (0, 0, 0), (21, 31, 0), (23, 0, 0), (10, 0, 1)]
)
def test_create_rejects_invalid_schedule_without_saving(
    setup_service, hour, minute, deadline_delta
):
    service, shows, _, _ = setup_service
    with pytest.raises(InvalidShowtimeSchedule):
        asyncio.run(service.create(data(hour, minute, deadline_delta)))
    shows.add_showtime.assert_not_awaited()


@pytest.mark.parametrize("missing", ["film", "hall"])
def test_create_rejects_missing_or_inactive_entities(setup_service, missing):
    service, shows, films, halls = setup_service
    repository = films if missing == "film" else halls
    repository.get_active_by_id.return_value = None
    with pytest.raises(FilmNotFound if missing == "film" else HallNotFound):
        asyncio.run(service.create(data()))
    shows.add_showtime.assert_not_awaited()
    if missing == "film":
        halls.get_active_by_id.assert_not_awaited()


def test_create_preserves_schedule_conflict(setup_service):
    service, shows, _, _ = setup_service
    shows.add_showtime.side_effect = ShowtimeOverlap
    with pytest.raises(ShowtimeOverlap):
        asyncio.run(service.create(data()))


def test_get_by_id_preserves_repository_result(setup_service):
    from uuid import uuid4

    service, shows, _, _ = setup_service
    expected = SimpleNamespace()
    shows.get_by_id = AsyncMock(return_value=expected)
    showtime_id = uuid4()
    assert asyncio.run(service.get_by_id(showtime_id)) is expected
    shows.get_by_id.assert_awaited_once_with(showtime_id)


def test_get_by_id_raises_when_missing(setup_service):
    from app.exceptions import ShowtimeNotFound

    service, shows, _, _ = setup_service
    shows.get_by_id = AsyncMock(return_value=None)
    with pytest.raises(ShowtimeNotFound):
        asyncio.run(service.get_by_id(uuid4()))


def test_create_snapshots_both_seat_categories(setup_service):
    service, shows, _, _ = setup_service
    request = data()
    result = asyncio.run(service.create(request))
    shows.seats.get_list_active.assert_awaited_once_with(request.hall_id)
    shows.snapshots.add_many.assert_awaited_once()
    snapshots = shows.snapshots.add_many.await_args.args[0]
    assert [(seat.seat_type, seat.price_rub) for seat in snapshots] == [
        (SeatType.STANDARD, request.standard_price_rub),
        (SeatType.VIP, request.vip_price_rub),
    ]
    assert [seat.seat_id for seat in snapshots] == [
        seat.id for seat in shows.seats.get_list_active.return_value
    ]
    assert all(seat.showtime_id == result.id for seat in snapshots)


def test_create_rejects_empty_hall_without_inserting_snapshots(setup_service):
    service, shows, _, _ = setup_service
    shows.seats.get_list_active.return_value = []
    with pytest.raises(EmptyHall):
        asyncio.run(service.create(data()))
    shows.add_showtime.assert_not_awaited()
    shows.snapshots.add_many.assert_not_awaited()
