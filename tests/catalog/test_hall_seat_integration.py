import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app.core.db import make_engine, make_session_factory
from app.models.hall import Hall
from app.models.seat import Seat, SeatType
from app.repositories.hall import HallRepository
from app.repositories.seat import SeatRepository

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def session():
    url = os.getenv("CINEMA_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set CINEMA_TEST_DATABASE_URL")
    parsed = make_url(url)
    assert parsed.drivername == "postgresql+asyncpg"
    assert (parsed.database or "").endswith("_test")
    engine = make_engine(url)
    try:
        async with make_session_factory(engine)() as session:
            yield session
    finally:
        await engine.dispose()


async def add_hall(session):
    hall = Hall(name=uuid4().hex)
    session.add(hall)
    await session.flush()
    return hall


async def test_hall_repository_returns_only_active_hall(session):
    active = await add_hall(session)
    archived = Hall(name=uuid4().hex, is_active=False)
    session.add(archived)
    await session.flush()
    repository = HallRepository(session)
    assert await repository.get_active_by_id(active.id) is active
    assert await repository.get_active_by_id(archived.id) is None
    assert await repository.get_active_by_id(uuid4()) is None


async def test_seat_repository_filters_hall_activity_and_sorts_numbers(session):
    hall = await add_hall(session)
    other = await add_hall(session)
    rows = [
        Seat(
            hall_id=hall.id,
            row_number=row,
            seat_number=number,
            seat_type=SeatType.STANDARD,
            is_active=active,
        )
        for row, number, active in [(2, 1, True), (1, 10, True), (1, 2, True), (1, 1, False)]
    ]
    session.add_all(rows)
    session.add(Seat(hall_id=other.id, row_number=1, seat_number=1, seat_type=SeatType.VIP))
    await session.flush()
    repository = SeatRepository(session)
    result = await repository.get_list_active(hall.id)
    assert [seat.id for seat in result] == [rows[2].id, rows[1].id, rows[0].id]
    assert await repository.get_list_active(uuid4()) == []
    empty = await add_hall(session)
    assert await repository.get_list_active(empty.id) == []


async def test_hall_seat_defaults_and_repeated_numbers(session):
    halls = [await add_hall(session), await add_hall(session)]
    seats = [
        Seat(hall_id=halls[0].id, row_number=1, seat_number=1, seat_type=SeatType.STANDARD),
        Seat(hall_id=halls[0].id, row_number=1, seat_number=2, seat_type=SeatType.VIP),
        Seat(hall_id=halls[0].id, row_number=2, seat_number=1, seat_type=SeatType.STANDARD),
        Seat(hall_id=halls[1].id, row_number=1, seat_number=1, seat_type=SeatType.STANDARD),
    ]
    session.add_all(seats)
    await session.flush()
    for row in [*halls, *seats]:
        assert row.id.version == 7
        assert row.is_active is True
        assert row.created_at.tzinfo is not None
    assert (
        await session.scalar(
            text("SELECT seat_type FROM seats WHERE id = :id"), {"id": seats[1].id}
        )
        == "vip"
    )


@pytest.mark.parametrize(
    "case",
    [
        "duplicate_name",
        "duplicate_seat",
        "row_zero",
        "row_negative",
        "seat_zero",
        "seat_negative",
        "missing_hall",
        "invalid_type",
        "delete_hall",
    ],
)
async def test_database_rejects_invalid_hall_seat_state(session, case):
    hall = await add_hall(session)
    seat = Seat(hall_id=hall.id, row_number=1, seat_number=1, seat_type=SeatType.STANDARD)
    session.add(seat)
    await session.flush()
    with pytest.raises(IntegrityError):
        if case == "duplicate_name":
            session.add(Hall(name=hall.name))
        elif case == "delete_hall":
            await session.execute(delete(Hall).where(Hall.id == hall.id))
        else:
            values = dict(hall_id=hall.id, row_number=1, seat_number=1, seat_type=SeatType.STANDARD)
            if case.startswith("row_"):
                values["row_number"] = 0 if case == "row_zero" else -1
            elif case.startswith("seat_"):
                values["seat_number"] = 0 if case == "seat_zero" else -1
            elif case == "missing_hall":
                values["hall_id"] = uuid4()
            elif case == "invalid_type":
                values.update(seat_type="unknown", seat_number=2)
            session.add(Seat(**values))
        await session.flush()
