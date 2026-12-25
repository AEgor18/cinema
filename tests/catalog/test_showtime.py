import asyncio
import os
from datetime import UTC, date, datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from httpx2 import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import delete, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app.core.db import make_engine, make_session_factory
from app.dependencies import get_current_user
from app.exceptions import AgeConflict, IdempotencyKeyConflict, SeatHoldConflict, ShowtimeSeatIds
from app.main import app
from app.models.film import Film
from app.models.hall import Hall
from app.models.order import Order
from app.models.order_event_outbox import OrderEventBox, OrderEventBoxType
from app.models.seat import Seat, SeatType
from app.models.seat_hold import SeatHold
from app.models.seat_hold_request import SeatHoldRequest
from app.models.showtime import Showtime, ShowtimeStatus
from app.models.showtime_seat import ShowtimeSeat
from app.models.ticket import Ticket
from app.models.user import User
from app.repositories.film import FilmRepository
from app.repositories.hall import HallRepository
from app.repositories.order import OrderRepository
from app.repositories.order_event_outbox import OrderEventOutboxRepository
from app.repositories.seat import SeatRepository
from app.repositories.seat_hold import SeatHoldRepository
from app.repositories.seat_hold_request import SeatHoldRequestRepository
from app.repositories.showtime import ShowtimeRepository
from app.repositories.showtime_seat import ShowtimeSeatRepository
from app.repositories.ticket import TicketRepository
from app.schemas.showtime import ShowtimeCreate
from app.services.showtime import ShowtimeService

ADULT_BIRTH_DATE = date(1990, 1, 1)


@pytest.fixture
async def order_api(hold_setup, monkeypatch):
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory.begin() as session:
        service = make_hold_service(session)
        orders = []
        for selected in (list(reversed(seat_ids[:2])), seat_ids[2:]):
            hold = await service.hold_seats(
                showtime_id=showtime_id,
                seat_ids=selected,
                user_id=users[0],
                user_birthdate=ADULT_BIRTH_DATE,
            )
            orders.append(
                await service.confirm_hold(
                    showtime_id=showtime_id,
                    hold_id=hold.id,
                    user_id=users[0],
                    user_birthdate=ADULT_BIRTH_DATE,
                )
            )

    def authenticate(user_id):
        monkeypatch.setitem(
            app.dependency_overrides,
            get_current_user,
            lambda: User(id=user_id, birth_date=ADULT_BIRTH_DATE),
        )

    authenticate(users[0])
    monkeypatch.setattr(app.state, "session_factory", factory, raising=False)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, orders, seat_ids, users, authenticate


@pytest.mark.anyio
async def test_order_details_returns_all_tickets_in_seat_order(order_api):
    client, orders, seat_ids, _, _ = order_api
    response = await client.get(f"/orders/{orders[0].id}")

    assert response.status_code == 200
    body = response.json()
    assert body["order_id"] == str(orders[0].id)
    assert [
        (
            ticket["showtime_seat_id"],
            ticket["row_number"],
            ticket["seat_number"],
            ticket["price_rub"],
        )
        for ticket in body["tickets"]
    ] == [(str(seat_ids[0]), 1, 1, 300), (str(seat_ids[1]), 1, 2, 300)]


@pytest.mark.anyio
async def test_foreign_order_is_indistinguishable_from_missing_order(order_api):
    client, orders, _, users, authenticate = order_api
    authenticate(users[1])
    foreign = await client.get(f"/orders/{orders[0].id}")
    missing = await client.get(f"/orders/{uuid4()}")
    history = await client.get("/orders")

    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json() == {"detail": "Order not found"}
    assert history.status_code == 200
    assert history.json() == []


@pytest.mark.anyio
async def test_order_history_paginates_orders_with_multiple_tickets(order_api):
    client, orders, _, _, _ = order_api
    expected = sorted(orders, key=lambda order: (order.created_at, order.id), reverse=True)
    for offset, order in enumerate(expected):
        response = await client.get("/orders", params={"limit": 1, "offset": offset})
        assert response.status_code == 200
        assert [item["id"] for item in response.json()] == [str(order.id)]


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
        standard_price_rub=300,
        vip_price_rub=500,
        film_id=uuid4(),
        hall_id=uuid4(),
        starts_at=moment(10),
        booking_closes_at=moment(10),
    )
    values[field] = datetime(2030, 1, 1, 10)
    with pytest.raises(ValidationError):
        ShowtimeCreate(**values)


def test_create_accepts_offsets_and_rejects_calculated_fields():
    values = dict(
        standard_price_rub=300,
        vip_price_rub=500,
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
            showtime_ids = select(Showtime.id).where(Showtime.hall_id == hall.id)
            await session.execute(delete(Ticket).where(Ticket.showtime_id.in_(showtime_ids)))
            await session.execute(delete(Order).where(Order.showtime_id.in_(showtime_ids)))
            await session.execute(
                delete(ShowtimeSeat).where(ShowtimeSeat.showtime_id.in_(showtime_ids))
            )
            await session.execute(delete(SeatHold).where(SeatHold.showtime_id.in_(showtime_ids)))
            await session.execute(delete(Seat).where(Seat.hall_id == hall.id))
            await session.execute(delete(Showtime).where(Showtime.hall_id == hall.id))
            await session.execute(delete(Hall).where(Hall.id == hall.id))
            await session.execute(delete(Film).where(Film.id == film.id))
        await engine.dispose()


@pytest.mark.anyio
@pytest.mark.parametrize("fail", [False, True])
async def test_create_showtime_and_seats_are_atomic(database, fail):
    factory, film_id, hall_id = database
    chairs = [
        Seat(hall_id=hall_id, row_number=1, seat_number=1, seat_type=SeatType.STANDARD),
        Seat(hall_id=hall_id, row_number=1, seat_number=2, seat_type=SeatType.VIP),
        Seat(hall_id=hall_id, row_number=1, seat_number=3, seat_type=SeatType.VIP, is_active=False),
    ]
    async with factory.begin() as session:
        session.add_all(chairs)

    class FailingSeatRepository(ShowtimeSeatRepository):
        async def add_many(self, seats):
            await super().add_many(seats)
            await self._session.execute(
                update(ShowtimeSeat).where(ShowtimeSeat.id == seats[0].id).values(price_rub=0)
            )

    async def create():
        async with factory.begin() as session:
            repository = FailingSeatRepository(session) if fail else ShowtimeSeatRepository(session)
            service = ShowtimeService(
                ShowtimeRepository(session),
                FilmRepository(session),
                HallRepository(session),
                repository,
                SeatRepository(session),
                SeatHoldRepository(session),
                OrderRepository(session),
                TicketRepository(session),
                SeatHoldRequestRepository(session),
                OrderEventOutboxRepository(session),
            )
            await service.create(
                ShowtimeCreate(
                    film_id=film_id,
                    hall_id=hall_id,
                    starts_at=moment(10),
                    booking_closes_at=moment(10),
                    standard_price_rub=300,
                    vip_price_rub=500,
                )
            )

    if fail:
        with pytest.raises(IntegrityError) as error:
            await create()
        assert error.value.driver_exception.constraint_name == "ck_showtime_seats_price_positive"
    else:
        await create()

    async with factory() as session:
        shows = (await session.scalars(select(Showtime).where(Showtime.hall_id == hall_id))).all()
        snapshots = (
            await session.scalars(
                select(ShowtimeSeat)
                .where(ShowtimeSeat.seat_id.in_([chair.id for chair in chairs]))
                .order_by(ShowtimeSeat.seat_number)
            )
        ).all()
    if fail:
        assert not shows
        assert not snapshots
    else:
        assert len(shows) == 1
        assert [(item.seat_id, item.seat_type, item.price_rub) for item in snapshots] == [
            (chairs[0].id, SeatType.STANDARD, 300),
            (chairs[1].id, SeatType.VIP, 500),
        ]
        assert all(item.showtime_id == shows[0].id for item in snapshots)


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


@pytest.fixture
async def hold_setup(database):
    factory, film_id, hall_id = database
    start = datetime.now(MOSCOW).replace(hour=10, minute=0, second=0, microsecond=0)
    users = [
        User(
            username=uuid4().hex,
            email=f"{uuid4().hex}@example.test",
            password_hash="test",
            birth_date=ADULT_BIRTH_DATE,
        )
        for _ in range(2)
    ]
    async with factory.begin() as session:
        session.add_all(users)
        session.add_all(
            Seat(hall_id=hall_id, row_number=1, seat_number=i, seat_type=SeatType.STANDARD)
            for i in range(1, 4)
        )
        await session.flush()
        service = make_hold_service(session)
        show = await service.create(
            ShowtimeCreate(
                film_id=film_id,
                hall_id=hall_id,
                starts_at=start + timedelta(days=1),
                booking_closes_at=start + timedelta(days=1),
                standard_price_rub=300,
                vip_price_rub=500,
            )
        )
        seats = await ShowtimeSeatRepository(session).get_seats(show.id)
    try:
        yield factory, show.id, [seat.id for seat in seats], [user.id for user in users]
    finally:
        async with factory.begin() as session:
            await session.execute(
                update(ShowtimeSeat).where(ShowtimeSeat.showtime_id == show.id).values(hold_id=None)
            )
            await session.execute(delete(Ticket).where(Ticket.showtime_id == show.id))
            order_ids = select(Order.id).where(Order.showtime_id == show.id)
            await session.execute(
                delete(OrderEventBox).where(OrderEventBox.order_id.in_(order_ids))
            )
            await session.execute(delete(Order).where(Order.showtime_id == show.id))
            await session.execute(
                delete(SeatHoldRequest).where(SeatHoldRequest.showtime_id == show.id)
            )
            await session.execute(delete(SeatHold).where(SeatHold.showtime_id == show.id))
            await session.execute(delete(User).where(User.id.in_([user.id for user in users])))


def make_hold_service(session, ticket_repository=None):
    return ShowtimeService(
        ShowtimeRepository(session),
        FilmRepository(session),
        HallRepository(session),
        ShowtimeSeatRepository(session),
        SeatRepository(session),
        SeatHoldRepository(session),
        OrderRepository(session),
        ticket_repository or TicketRepository(session),
        SeatHoldRequestRepository(session),
        OrderEventOutboxRepository(session),
    )


@pytest.mark.anyio
async def test_hold_replaces_expired_hold(hold_setup):
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory.begin() as session:
        old_hold = await make_hold_service(session).hold_seats(
            showtime_id=showtime_id,
            seat_ids=seat_ids[:2],
            user_id=users[0],
            user_birthdate=ADULT_BIRTH_DATE,
        )
        assert old_hold.expires_at - old_hold.created_at == timedelta(minutes=10)
        now = datetime.now(UTC)
        old_hold.created_at = now - timedelta(minutes=11)
        old_hold.expires_at = now - timedelta(minutes=1)

    async with factory.begin() as session:
        new_hold = await make_hold_service(session).hold_seats(
            showtime_id=showtime_id,
            seat_ids=seat_ids[1:],
            user_id=users[1],
            user_birthdate=ADULT_BIRTH_DATE,
        )

    async with factory() as session:
        seats = await ShowtimeSeatRepository(session).get_seats(showtime_id)
        assert new_hold.id != old_hold.id
        assert [seat.hold_id for seat in seats] == [old_hold.id, new_hold.id, new_hold.id]


@pytest.mark.anyio
async def test_overlapping_holds_commit_only_one_group(hold_setup):
    factory, showtime_id, seat_ids, users = hold_setup

    async def hold(selection, user_id):
        try:
            async with factory.begin() as session:
                return await make_hold_service(session).hold_seats(
                    showtime_id=showtime_id,
                    seat_ids=selection,
                    user_id=user_id,
                    user_birthdate=ADULT_BIRTH_DATE,
                )
        except SeatHoldConflict:
            return None

    selections = (seat_ids[:2], seat_ids[1:])
    async with asyncio.timeout(10):
        results = await asyncio.gather(hold(selections[0], users[0]), hold(selections[1], users[1]))

    winners = [
        (result, selection)
        for result, selection in zip(results, selections, strict=True)
        if result is not None
    ]
    assert len(winners) == 1
    winner, selection = winners[0]
    async with factory() as session:
        seats = await ShowtimeSeatRepository(session).get_seats(showtime_id)
        assert {seat.id: seat.hold_id for seat in seats} == {
            seat_id: winner.id if seat_id in selection else None for seat_id in seat_ids
        }
        assert (
            await session.scalars(select(SeatHold.id).where(SeatHold.showtime_id == showtime_id))
        ).all() == [winner.id]


@pytest.mark.anyio
async def test_concurrent_confirmation_creates_one_order_and_blocks_new_holds(hold_setup):
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory.begin() as session:
        hold = await make_hold_service(session).hold_seats(
            showtime_id=showtime_id,
            seat_ids=seat_ids[:2],
            user_id=users[0],
            user_birthdate=ADULT_BIRTH_DATE,
        )

    async def confirm():
        async with factory.begin() as session:
            return await make_hold_service(session).confirm_hold(
                showtime_id=showtime_id,
                hold_id=hold.id,
                user_id=users[0],
                user_birthdate=ADULT_BIRTH_DATE,
            )

    async with asyncio.timeout(10):
        first, second = await asyncio.gather(confirm(), confirm())

    assert first.id == second.id
    assert first.user_id == users[0]
    with pytest.raises(SeatHoldConflict):
        async with factory.begin() as session:
            await make_hold_service(session).hold_seats(
                showtime_id=showtime_id,
                seat_ids=seat_ids[1:],
                user_id=users[1],
                user_birthdate=ADULT_BIRTH_DATE,
            )

    async with factory() as session:
        assert (await session.scalars(select(Order.id).where(Order.hold_id == hold.id))).all() == [
            first.id
        ]
        event = (
            await session.scalars(select(OrderEventBox).where(OrderEventBox.order_id == first.id))
        ).one()
        assert event.event_type is OrderEventBoxType.ORDER_CONFIRMED
        assert event.published_at is None
        tickets = (await session.scalars(select(Ticket).where(Ticket.order_id == first.id))).all()
        assert {ticket.showtime_seat_id: ticket.price_rub for ticket in tickets} == {
            seat_id: 300 for seat_id in seat_ids[:2]
        }
        seats = await ShowtimeSeatRepository(session).get_seats(showtime_id)
        assert all(seat.hold_id is None for seat in seats)


@pytest.mark.anyio
async def test_rollback_discards_order_tickets_and_flushed_event(hold_setup):
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory.begin() as session:
        hold = await make_hold_service(session).hold_seats(
            showtime_id=showtime_id,
            seat_ids=seat_ids[:2],
            user_id=users[0],
            user_birthdate=ADULT_BIRTH_DATE,
        )

    async with factory() as session:
        order = await make_hold_service(session).confirm_hold(
            showtime_id=showtime_id,
            hold_id=hold.id,
            user_id=users[0],
            user_birthdate=ADULT_BIRTH_DATE,
        )
        order_id = order.id
        await session.flush()
        event_id = (
            await session.scalars(
                select(OrderEventBox.id).where(OrderEventBox.order_id == order_id)
            )
        ).one()
        await session.rollback()

    async with factory() as session:
        assert await session.get(Order, order_id) is None
        assert await session.get(OrderEventBox, event_id) is None
        assert await session.scalar(select(Ticket.id).where(Ticket.order_id == order_id)) is None


@pytest.mark.anyio
async def test_failed_ticket_write_rolls_back_order_and_keeps_hold(hold_setup):
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory.begin() as session:
        hold = await make_hold_service(session).hold_seats(
            showtime_id=showtime_id,
            seat_ids=seat_ids[:2],
            user_id=users[0],
            user_birthdate=ADULT_BIRTH_DATE,
        )

    class FailingTicketRepository(TicketRepository):
        async def add_tickets(self, tickets):
            await super().add_tickets(tickets[:1])
            tickets[1].price_rub = 0
            return await super().add_tickets(tickets[1:])

    with pytest.raises(IntegrityError) as error:
        async with factory.begin() as session:
            service = make_hold_service(session, FailingTicketRepository(session))
            await service.confirm_hold(
                showtime_id=showtime_id,
                hold_id=hold.id,
                user_id=users[0],
                user_birthdate=ADULT_BIRTH_DATE,
            )

    assert error.value.driver_exception.constraint_name == "ck_tickets_price_positive"
    async with factory() as session:
        assert await session.scalar(select(Order.id).where(Order.hold_id == hold.id)) is None
        assert (
            await session.scalar(select(Ticket.id).where(Ticket.showtime_id == showtime_id)) is None
        )
        seats = await ShowtimeSeatRepository(session).get_seats(showtime_id)
        assert [seat.hold_id for seat in seats] == [hold.id, hold.id, None]


@pytest.mark.anyio
async def test_seat_availability_distinguishes_sold_held_and_free_seats(hold_setup):
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory.begin() as session:
        service = make_hold_service(session)
        sold = await service.hold_seats(
            showtime_id=showtime_id,
            seat_ids=seat_ids[:1],
            user_id=users[0],
            user_birthdate=ADULT_BIRTH_DATE,
        )
        await service.confirm_hold(
            showtime_id=showtime_id,
            hold_id=sold.id,
            user_id=users[0],
            user_birthdate=ADULT_BIRTH_DATE,
        )
        held = await service.hold_seats(
            showtime_id=showtime_id,
            seat_ids=seat_ids[1:2],
            user_id=users[1],
            user_birthdate=ADULT_BIRTH_DATE,
        )

    async with factory() as session:
        seats = await make_hold_service(session).get_seats_with_availability(showtime_id)
        assert [seat.id for seat in seats] == seat_ids
        assert [seat.is_available for seat in seats] == [False, False, True]

        at_expiry = await ShowtimeSeatRepository(session).get_seats_with_availability(
            showtime_id, held.expires_at
        )
        assert [available for _, available in at_expiry] == [False, True, True]


@pytest.mark.anyio
@pytest.mark.parametrize("cancelled", [False, True])
async def test_seat_availability_keeps_all_seats_when_sales_are_closed(hold_setup, cancelled):
    factory, showtime_id, seat_ids, _ = hold_setup
    changes = (
        {"status": ShowtimeStatus.CANCELLED}
        if cancelled
        else {"booking_closes_at": datetime.now(UTC)}
    )
    async with factory.begin() as session:
        await session.execute(update(Showtime).where(Showtime.id == showtime_id).values(**changes))
        seats = await make_hold_service(session).get_seats_with_availability(showtime_id)

    assert [seat.id for seat in seats] == seat_ids
    assert [seat.is_available for seat in seats] == [False, False, False]


@pytest.fixture
async def cancel_api(hold_setup, monkeypatch):
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory.begin() as session:
        hold = await make_hold_service(session).hold_seats(
            showtime_id=showtime_id,
            seat_ids=seat_ids[:2],
            user_id=users[0],
            user_birthdate=ADULT_BIRTH_DATE,
        )

    current_user = User(id=users[0], birth_date=ADULT_BIRTH_DATE)
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: current_user)
    monkeypatch.setattr(app.state, "session_factory", factory, raising=False)
    path = f"/showtimes/{showtime_id}/holds/{hold.id}"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, path, hold, current_user


@pytest.mark.anyio
async def test_cancel_hold_releases_only_its_seats_and_is_idempotent(cancel_api, hold_setup):
    client, path, hold, _ = cancel_api
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory.begin() as session:
        other_hold = await make_hold_service(session).hold_seats(
            showtime_id=showtime_id,
            seat_ids=seat_ids[2:],
            user_id=users[1],
            user_birthdate=ADULT_BIRTH_DATE,
        )

    for _ in range(2):
        response = await client.delete(path)
        assert response.status_code == 204
        assert response.content == b""

    confirmation = await client.post(f"{path}/confirm")
    assert confirmation.status_code == 409
    assert confirmation.json() == {"detail": "Seat hold has no seats"}
    async with factory() as session:
        seats = await ShowtimeSeatRepository(session).get_seats(showtime_id)
        assert [seat.hold_id for seat in seats] == [None, None, other_hold.id]
        assert await session.get(SeatHold, hold.id) is not None


@pytest.mark.anyio
@pytest.mark.parametrize("case", ["foreign", "wrong_showtime", "missing", "anonymous", "invalid"])
async def test_cancel_hold_rejects_invalid_requests_without_releasing_seats(
    cancel_api, hold_setup, monkeypatch, case
):
    client, path, hold, current_user = cancel_api
    factory, showtime_id, _, users = hold_setup
    if case == "foreign":
        current_user.id = users[1]
    elif case == "wrong_showtime":
        path = f"/showtimes/{uuid4()}/holds/{hold.id}"
    elif case == "missing":
        path = f"/showtimes/{showtime_id}/holds/{uuid4()}"
    elif case == "anonymous":
        monkeypatch.delitem(app.dependency_overrides, get_current_user)
    else:
        path = f"/showtimes/{showtime_id}/holds/invalid"

    response = await client.delete(path)

    assert response.status_code == {"anonymous": 401, "invalid": 422}.get(case, 404)
    if response.status_code == 404:
        assert response.json() == {"detail": "Seat hold not found"}
    async with factory() as session:
        seats = await ShowtimeSeatRepository(session).get_seats(showtime_id)
        assert [seat.hold_id for seat in seats] == [hold.id, hold.id, None]


@pytest.mark.anyio
async def test_cancel_expired_hold_preserves_seat_reassigned_to_another_user(
    cancel_api, hold_setup
):
    client, path, hold, _ = cancel_api
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory.begin() as session:
        expired = await session.get(SeatHold, hold.id)
        now = datetime.now(UTC)
        expired.created_at = now - timedelta(minutes=11)
        expired.expires_at = now - timedelta(minutes=1)

    async with factory.begin() as session:
        replacement = await make_hold_service(session).hold_seats(
            showtime_id=showtime_id,
            seat_ids=seat_ids[1:2],
            user_id=users[1],
            user_birthdate=ADULT_BIRTH_DATE,
        )

    assert (await client.delete(path)).status_code == 204
    async with factory() as session:
        seats = await ShowtimeSeatRepository(session).get_seats(showtime_id)
        assert [seat.hold_id for seat in seats] == [None, replacement.id, None]


@pytest.mark.anyio
async def test_cancel_confirmed_hold_preserves_purchase(cancel_api, hold_setup):
    client, path, _, _ = cancel_api
    factory, _, _, _ = hold_setup
    original = await client.post(f"{path}/confirm")
    assert original.status_code == 200

    cancellation = await client.delete(path)
    assert cancellation.status_code == 409
    assert cancellation.json() == {"detail": "Seat hold is already confirmed"}
    assert (await client.post(f"{path}/confirm")).json() == original.json()
    async with factory() as session:
        order_id = UUID(original.json()["id"])
        event = (
            await session.scalars(select(OrderEventBox).where(OrderEventBox.order_id == order_id))
        ).one()
        assert event.event_type is OrderEventBoxType.ORDER_CONFIRMED
        assert event.published_at is None


@pytest.mark.anyio
async def test_cancel_and_confirm_allow_only_one_outcome(cancel_api, hold_setup):
    client, path, hold, _ = cancel_api
    factory, showtime_id, seat_ids, _ = hold_setup
    async with asyncio.timeout(10):
        cancellation, confirmation = await asyncio.gather(
            client.delete(path), client.post(f"{path}/confirm")
        )

    outcome = (cancellation.status_code, confirmation.status_code)
    assert outcome in {(204, 409), (409, 200)}
    async with factory() as session:
        order = await OrderRepository(session).get_by_hold_id(hold.id)
        tickets = (
            await session.scalars(select(Ticket).where(Ticket.showtime_id == showtime_id))
        ).all()
        seats = await ShowtimeSeatRepository(session).get_seats(showtime_id)
        assert all(seat.hold_id is None for seat in seats)
        if outcome == (204, 409):
            assert confirmation.json() == {"detail": "Seat hold has no seats"}
            assert order is None
            assert tickets == []
        else:
            assert cancellation.json() == {"detail": "Seat hold is already confirmed"}
            assert str(order.id) == confirmation.json()["id"]
            assert {ticket.showtime_seat_id for ticket in tickets} == set(seat_ids[:2])


@pytest.mark.anyio
@pytest.mark.parametrize("stage", ["hold", "confirm"])
async def test_age_limit_rejects_day_before_birthday_and_accepts_birthday(hold_setup, stage):
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory.begin() as session:
        showtime = await session.get(Showtime, showtime_id)
        event_date = showtime.starts_at.astimezone(MOSCOW).date()
        birthday = event_date.replace(year=event_date.year - 18, day=1)
        birthday += timedelta(days=event_date.day - 1)
        underage = birthday + timedelta(days=1)
        film = await session.get(Film, showtime.film_id)
        film.minimum_age = 18
        service = make_hold_service(session)

        if stage == "hold":
            with pytest.raises(AgeConflict):
                await service.hold_seats(
                    showtime_id=showtime_id,
                    seat_ids=seat_ids[:1],
                    user_id=users[0],
                    user_birthdate=underage,
                )
            assert (
                await session.scalar(select(SeatHold.id).where(SeatHold.showtime_id == showtime_id))
                is None
            )

        hold = await service.hold_seats(
            showtime_id=showtime_id,
            seat_ids=seat_ids[:1],
            user_id=users[0],
            user_birthdate=birthday,
        )

    if stage == "confirm":
        with pytest.raises(AgeConflict):
            async with factory.begin() as session:
                await make_hold_service(session).confirm_hold(
                    showtime_id=showtime_id,
                    hold_id=hold.id,
                    user_id=users[0],
                    user_birthdate=underage,
                )
        async with factory.begin() as session:
            assert await OrderRepository(session).get_by_hold_id(hold.id) is None
            await make_hold_service(session).confirm_hold(
                showtime_id=showtime_id,
                hold_id=hold.id,
                user_id=users[0],
                user_birthdate=birthday,
            )


@pytest.mark.anyio
async def test_hold_request_key_is_unique_per_user(hold_setup):
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory.begin() as session:
        repo = SeatHoldRequestRepository(session)
        created = await repo.try_claim(users[0], "request-1", showtime_id, seat_ids)
        assert created is not None
        assert created.hold_id is None

    async with factory.begin() as session:
        repo = SeatHoldRequestRepository(session)
        assert await repo.try_claim(users[0], "request-1", showtime_id, seat_ids[:1]) is None
        original = await repo.get_by_key(users[0], "request-1")
        assert original is not None
        assert (original.id, original.showtime_id, original.seat_ids) == (
            created.id,
            showtime_id,
            seat_ids,
        )
        assert await repo.get_by_key(users[1], "request-1") is None
        assert await repo.try_claim(users[1], "request-1", showtime_id, seat_ids) is not None


@pytest.mark.anyio
async def test_hold_request_key_can_be_reclaimed_after_rollback(hold_setup):
    factory, showtime_id, seat_ids, users = hold_setup
    async with factory() as session:
        repo = SeatHoldRequestRepository(session)
        assert await repo.try_claim(users[0], "request-1", showtime_id, seat_ids) is not None
        await session.rollback()

    async with factory.begin() as session:
        repo = SeatHoldRequestRepository(session)
        assert await repo.get_by_key(users[0], "request-1") is None
        assert await repo.try_claim(users[0], "request-1", showtime_id, seat_ids) is not None


@pytest.mark.anyio
async def test_parallel_hold_request_claims_create_one_record(hold_setup):
    factory, showtime_id, seat_ids, users = hold_setup

    async def claim():
        async with factory.begin() as session:
            repo = SeatHoldRequestRepository(session)
            return await repo.try_claim(users[0], "request-1", showtime_id, seat_ids)

    async with asyncio.timeout(10):
        claims = await asyncio.gather(claim(), claim())

    winners = [claim.id for claim in claims if claim is not None]
    assert len(winners) == 1
    async with factory() as session:
        stored = await SeatHoldRequestRepository(session).get_by_key(users[0], "request-1")
        assert stored is not None
        assert stored.id == winners[0]


@pytest.mark.anyio
async def test_parallel_hold_replay_returns_same_result_and_rejects_changed_seats(hold_setup):
    factory, showtime_id, seat_ids, users = hold_setup
    selection = seat_ids[:2]

    async def hold(selected):
        async with factory.begin() as session:
            return await make_hold_service(session).hold_seats(
                user_id=users[0],
                user_birthdate=ADULT_BIRTH_DATE,
                showtime_id=showtime_id,
                seat_ids=selected,
                idempotency_key="parallel-hold",
            )

    async with asyncio.timeout(10):
        first, replay = await asyncio.gather(hold(selection), hold(selection[::-1]))

    assert (first.id, first.expires_at) == (replay.id, replay.expires_at)
    with pytest.raises(IdempotencyKeyConflict):
        await hold(seat_ids[1:])

    async with factory.begin() as session:
        expired = await session.get(SeatHold, first.id)
        now = datetime.now(UTC)
        expired.created_at = now - timedelta(minutes=11)
        expired.expires_at = now - timedelta(minutes=1)
        expires_at = expired.expires_at

    replay = await hold(selection)
    assert (replay.id, replay.expires_at) == (first.id, expires_at)


@pytest.mark.anyio
async def test_failed_hold_rolls_back_its_idempotency_key(hold_setup):
    factory, showtime_id, seat_ids, users = hold_setup
    with pytest.raises(ShowtimeSeatIds):
        async with factory.begin() as session:
            await make_hold_service(session).hold_seats(
                user_id=users[0],
                user_birthdate=ADULT_BIRTH_DATE,
                showtime_id=showtime_id,
                seat_ids=[uuid4()],
                idempotency_key="retry-after-failure",
            )

    async with factory.begin() as session:
        repo = SeatHoldRequestRepository(session)
        assert await repo.get_by_key(users[0], "retry-after-failure") is None
        hold = await make_hold_service(session).hold_seats(
            user_id=users[0],
            user_birthdate=ADULT_BIRTH_DATE,
            showtime_id=showtime_id,
            seat_ids=seat_ids[:1],
            idempotency_key="retry-after-failure",
        )
        request = await repo.get_by_key(users[0], "retry-after-failure")
        assert request is not None and request.hold_id == hold.id
