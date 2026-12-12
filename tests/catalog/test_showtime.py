import asyncio
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import delete
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app.core.db import make_engine, make_session_factory
from app.models.film import Film
from app.models.hall import Hall
from app.models.showtime import Showtime, ShowtimeStatus
from app.repositories.showtime import ShowtimeRepository
from app.schemas.showtime import ShowtimeCreate


@pytest.mark.anyio
async def test_list_filters_by_inclusive_end_and_scheduled_status(database):
    factory, film_id, hall_id = database
    exact = showtime(film_id, hall_id, start=moment(16))
    later = showtime(film_id, hall_id, start=moment(18, 30))
    cancelled = showtime(film_id, hall_id, start=moment(15), status=ShowtimeStatus.CANCELLED)
    async with factory() as session:
        session.add_all([later, cancelled, exact])
        await session.flush()
        repository = ShowtimeRepository(session)
        assert await repository.get_showtimes_by_film(film_id) == [exact, later]
        assert await repository.get_showtimes_by_film(
            film_id, start_time=moment(16), end_time=moment(18)
        ) == [exact]
        assert await repository.get_showtimes_by_film(film_id, start_time=moment(16, 1)) == [later]


MOSCOW = timezone(timedelta(hours=3))


def moment(hour, minute=0):
    return datetime(2030, 1, 1, hour, minute, tzinfo=MOSCOW)


def showtime(film_id, hall_id, start=None, **changes):
    start = start or moment(10)
    values = dict(
        film_id=film_id,
        hall_id=hall_id,
        starts_at=start,
        ends_at=start + timedelta(hours=2),
        hall_available_at=start + timedelta(hours=2, minutes=30),
        booking_closes_at=start,
    )
    values.update(changes)
    return Showtime(**values)


@pytest.mark.parametrize("field", ["starts_at", "booking_closes_at"])
def test_create_rejects_naive_datetime(field):
    values = dict(
        film_id=uuid4(), hall_id=uuid4(), starts_at=moment(10), booking_closes_at=moment(10)
    )
    values[field] = datetime(2030, 1, 1, 10)
    with pytest.raises(ValidationError):
        ShowtimeCreate(**values)


def test_create_accepts_offsets_and_rejects_calculated_fields():
    values = dict(
        film_id=uuid4(),
        hall_id=uuid4(),
        starts_at="2030-01-01T07:00:00Z",
        booking_closes_at=moment(10),
    )
    result = ShowtimeCreate(**values)
    assert result.starts_at == result.booking_closes_at
    with pytest.raises(ValidationError):
        ShowtimeCreate(**values, ends_at=moment(12))


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def database():
    url = os.getenv("CINEMA_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set CINEMA_TEST_DATABASE_URL")
    parsed = make_url(url)
    assert parsed.drivername == "postgresql+asyncpg" and (parsed.database or "").endswith("_test")
    engine = make_engine(url)
    factory = make_session_factory(engine)
    film = Film(
        title="Schedule test", duration_minutes=120, minimum_age=0, poster_object_key="test"
    )
    hall = Hall(name=uuid4().hex)
    try:
        async with factory.begin() as session:
            session.add_all([film, hall])
        yield factory, film.id, hall.id
    finally:
        async with factory.begin() as session:
            await session.execute(delete(Showtime).where(Showtime.hall_id == hall.id))
            await session.execute(delete(Hall).where(Hall.id == hall.id))
            await session.execute(delete(Film).where(Film.id == film.id))
        await engine.dispose()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "case", ["early", "late_cleanup", "zero_duration", "wrong_cleanup", "late_booking"]
)
async def test_database_rejects_invalid_schedule(database, case):
    factory, film, hall = database
    changes = {
        "early": dict(starts_at=moment(9, 59)),
        "late_cleanup": dict(
            ends_at=moment(23, 31), hall_available_at=moment(23, 31) + timedelta(minutes=30)
        ),
        "zero_duration": dict(ends_at=moment(10), hall_available_at=moment(10, 30)),
        "wrong_cleanup": dict(hall_available_at=moment(12, 29)),
        "late_booking": dict(booking_closes_at=moment(10, 1)),
    }[case]
    if case == "early":
        changes["booking_closes_at"] = moment(9)
    with pytest.raises(IntegrityError):
        async with factory.begin() as session:
            session.add(showtime(film, hall, **changes))


@pytest.mark.anyio
async def test_boundaries_and_cancelled_overlap(database):
    factory, film, hall = database
    async with factory.begin() as session:
        first = showtime(film, hall)
        session.add_all(
            [
                first,
                showtime(film, hall, start=moment(12, 30)),
                showtime(film, hall, start=moment(21, 30)),
                showtime(film, hall, status=ShowtimeStatus.CANCELLED),
            ]
        )
        await session.flush()
        assert first.id.version == 7
        assert first.status == ShowtimeStatus.SCHEDULED
        assert first.created_at.tzinfo is not None


@pytest.mark.anyio
async def test_concurrent_overlap_allows_exactly_one_commit(database):
    factory, film, hall = database
    gate = asyncio.Event()
    ready = 0

    async def insert():
        nonlocal ready
        async with factory() as session:
            ready += 1
            if ready == 2:
                gate.set()
            await gate.wait()
            session.add(showtime(film, hall))
            try:
                await session.commit()
                return "saved"
            except IntegrityError as exc:
                await session.rollback()
                assert exc.orig.sqlstate == "23P01"
                return "conflict"

    async with asyncio.timeout(10):
        results = await asyncio.gather(insert(), insert())
    assert sorted(results) == ["conflict", "saved"]
