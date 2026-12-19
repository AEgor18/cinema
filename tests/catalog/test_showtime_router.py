from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_current_user, get_session, get_showtime_service
from app.exceptions import (
    AgeConflict,
    EmptyHall,
    FilmNotFound,
    HallNotFound,
    IdempotencyKeyConflict,
    InvalidShowtimeSchedule,
    SeatHoldConflict,
    SeatHoldEmpty,
    SeatHoldExpired,
    SeatHoldNotFound,
    ShowtimeBookingClosed,
    ShowtimeNotFound,
    ShowtimeOverlap,
)
from app.main import app
from app.models.showtime import Showtime, ShowtimeStatus
from app.models.user import UserRole

BIRTH_DATE = date(1990, 1, 1)


@pytest.fixture
def showtime_api(monkeypatch):
    service = SimpleNamespace(create=AsyncMock(), hold_seats=AsyncMock(), confirm_hold=AsyncMock())
    monkeypatch.setitem(app.dependency_overrides, get_showtime_service, lambda: service)
    monkeypatch.setitem(
        app.dependency_overrides,
        get_current_user,
        lambda: SimpleNamespace(id=uuid4(), role=UserRole.ADMIN, birth_date=BIRTH_DATE),
    )
    client = TestClient(app)
    try:
        yield client, service
    finally:
        client.close()


def payload():
    return dict(
        standard_price_rub=300,
        vip_price_rub=500,
        film_id=str(uuid4()),
        hall_id=str(uuid4()),
        starts_at="2030-01-01T10:00:00+03:00",
        booking_closes_at="2030-01-01T10:00:00+03:00",
    )


def test_admin_creates_showtime_and_receives_public_schema(showtime_api):
    client, service = showtime_api
    data = payload()
    start = datetime.fromisoformat(data["starts_at"])
    result = Showtime(
        id=uuid4(),
        film_id=data["film_id"],
        hall_id=data["hall_id"],
        starts_at=start,
        ends_at=start + timedelta(hours=2),
        hall_available_at=start + timedelta(hours=2, minutes=30),
        booking_closes_at=start,
        status=ShowtimeStatus.SCHEDULED,
        created_at=datetime.now(UTC),
    )
    service.create.return_value = result
    response = client.post("/showtimes", json=data)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == str(result.id)
    assert body["film_id"] == data["film_id"]
    assert body["hall_id"] == data["hall_id"]
    assert body["status"] == "scheduled"
    assert datetime.fromisoformat(body["hall_available_at"]) == result.hall_available_at
    service.create.assert_awaited_once()
    assert service.create.call_args.args[0].starts_at == start


@pytest.mark.parametrize(
    "exception,status,detail",
    [
        (FilmNotFound, 404, "Film not found"),
        (HallNotFound, 404, "Hall not found"),
        (ShowtimeOverlap, 409, "Showtime is not available at this time"),
        (InvalidShowtimeSchedule, 422, "Invalid showtime schedule"),
        (EmptyHall, 422, "Hall has no active seats"),
    ],
)
def test_creation_maps_expected_errors(showtime_api, exception, status, detail):
    client, service = showtime_api
    service.create.side_effect = exception
    response = client.post("/showtimes", json=payload())
    assert response.status_code == status
    assert response.json() == {"detail": detail}


def test_regular_user_cannot_create(showtime_api, monkeypatch):
    client, service = showtime_api
    monkeypatch.setitem(
        app.dependency_overrides, get_current_user, lambda: SimpleNamespace(role=UserRole.USER)
    )
    response = client.post("/showtimes", json=payload())
    assert response.status_code == 403
    service.create.assert_not_awaited()


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer invalid"}])
def test_unauthenticated_request_cannot_create(showtime_api, monkeypatch, headers):
    client, service = showtime_api
    monkeypatch.delitem(app.dependency_overrides, get_current_user)

    async def session():
        yield SimpleNamespace()

    monkeypatch.setitem(app.dependency_overrides, get_session, session)
    monkeypatch.setenv("CINEMA_JWT_SIGNING_KEY", "test-signing-key-at-least-thirty-two-bytes")
    response = client.post("/showtimes", json=payload(), headers=headers)
    assert response.status_code == 401
    service.create.assert_not_awaited()


@pytest.mark.parametrize(
    "change",
    [
        {"starts_at": "2030-01-01T10:00:00"},
        {"film_id": "invalid"},
        {"ends_at": "2030-01-01T12:00:00+03:00"},
    ],
)
def test_invalid_input_does_not_reach_service(showtime_api, change):
    client, service = showtime_api
    response = client.post("/showtimes", json=payload() | change)
    assert response.status_code == 422
    service.create.assert_not_awaited()


@pytest.mark.parametrize("status_value", ["scheduled", "cancelled"])
def test_get_showtime_is_public_and_returns_status(showtime_api, monkeypatch, status_value):
    client, service = showtime_api
    monkeypatch.delitem(app.dependency_overrides, get_current_user)
    showtime_id = uuid4()
    start = datetime(2030, 1, 1, 10, tzinfo=UTC)
    service.get_by_id = AsyncMock(
        return_value=Showtime(
            id=showtime_id,
            film_id=uuid4(),
            hall_id=uuid4(),
            starts_at=start,
            ends_at=start + timedelta(hours=2),
            hall_available_at=start + timedelta(hours=2, minutes=30),
            booking_closes_at=start,
            status=ShowtimeStatus(status_value),
            created_at=start,
        )
    )
    response = client.get(f"/showtimes/{showtime_id}")
    assert response.status_code == 200
    assert response.json()["id"] == str(showtime_id)
    assert response.json()["status"] == status_value
    service.get_by_id.assert_awaited_once_with(showtime_id)


def test_get_missing_showtime_returns_404(showtime_api):
    from app.exceptions import ShowtimeNotFound

    client, service = showtime_api
    service.get_by_id = AsyncMock(side_effect=ShowtimeNotFound)
    response = client.get(f"/showtimes/{uuid4()}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Showtime not found"}


def test_get_invalid_showtime_id_returns_422(showtime_api):
    client, service = showtime_api
    service.get_by_id = AsyncMock()
    response = client.get("/showtimes/invalid")
    assert response.status_code == 422
    service.get_by_id.assert_not_awaited()


@pytest.mark.parametrize("is_available", [True, False, None])
def test_showtime_seats_response(showtime_api, is_available):
    from app.models.seat import SeatType
    from app.schemas.showtime_seat import ShowtimeSeatRead

    client, service = showtime_api
    showtime_id = uuid4()
    seats = []
    if is_available is not None:
        seats.append(
            ShowtimeSeatRead(
                id=uuid4(),
                showtime_id=showtime_id,
                seat_id=uuid4(),
                row_number=2,
                seat_number=3,
                seat_type=SeatType.VIP,
                price_rub=500,
                is_available=is_available,
            )
        )
    service.get_seats_with_availability = AsyncMock(return_value=seats)
    response = client.get(f"/showtimes/{showtime_id}/seats")
    assert response.status_code == 200
    assert response.json() == [seat.model_dump(mode="json") for seat in seats]
    service.get_seats_with_availability.assert_awaited_once_with(showtime_id)


def test_showtime_seats_missing_showtime(showtime_api):
    from app.exceptions import ShowtimeNotFound

    client, service = showtime_api
    service.get_seats_with_availability = AsyncMock(side_effect=ShowtimeNotFound)
    response = client.get(f"/showtimes/{uuid4()}/seats")
    assert response.status_code == 404
    assert response.json() == {"detail": "Showtime not found"}


def test_hold_returns_created_hold_for_authenticated_user(showtime_api, monkeypatch):
    client, service = showtime_api
    user_id, showtime_id, seat_id = uuid4(), uuid4(), uuid4()
    monkeypatch.setitem(
        app.dependency_overrides,
        get_current_user,
        lambda: SimpleNamespace(id=user_id, role=UserRole.USER, birth_date=BIRTH_DATE),
    )
    hold = SimpleNamespace(id=uuid4(), showtime_id=showtime_id, expires_at=datetime.now(UTC))
    service.hold_seats.return_value = hold

    response = client.post(f"/showtimes/{showtime_id}/holds", json=[str(seat_id)])

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": str(hold.id),
        "showtime_id": str(showtime_id),
        "seat_ids": [str(seat_id)],
        "expires_at": body["expires_at"],
    }
    assert datetime.fromisoformat(body["expires_at"]) == hold.expires_at
    service.hold_seats.assert_awaited_once_with(
        user_id=user_id,
        showtime_id=showtime_id,
        seat_ids=[seat_id],
        user_birthdate=BIRTH_DATE,
        idempotency_key=None,
    )


@pytest.mark.parametrize(
    "error,detail",
    [
        (ShowtimeBookingClosed, "Time for booking expired"),
        (SeatHoldConflict, "One or more seats is booked"),
        (AgeConflict, "Film has an age limit"),
    ],
)
def test_hold_maps_conflicts(showtime_api, error, detail):
    client, service = showtime_api
    service.hold_seats.side_effect = error

    response = client.post(f"/showtimes/{uuid4()}/holds", json=[str(uuid4())])

    assert response.status_code == 409
    assert response.json() == {"detail": detail}


def test_hold_reads_idempotency_header_and_maps_conflict(showtime_api):
    client, service = showtime_api
    service.hold_seats.side_effect = IdempotencyKeyConflict
    seat_id = uuid4()
    response = client.post(
        f"/showtimes/{uuid4()}/holds",
        json=[str(seat_id)],
        headers={"Idempotency-Key": "checkout-1"},
    )

    assert response.status_code == 409
    assert service.hold_seats.await_args.kwargs["idempotency_key"] == "checkout-1"
    assert service.hold_seats.await_args.kwargs["seat_ids"] == [seat_id]


@pytest.mark.parametrize("key", ["", "x" * 129])
def test_hold_rejects_invalid_idempotency_header(showtime_api, key):
    client, service = showtime_api
    response = client.post(
        f"/showtimes/{uuid4()}/holds",
        json=[str(uuid4())],
        headers={"Idempotency-Key": key},
    )

    assert response.status_code == 422
    service.hold_seats.assert_not_awaited()


def test_confirmation_returns_order_for_current_user(showtime_api, monkeypatch):
    client, service = showtime_api
    user_id, showtime_id, hold_id = uuid4(), uuid4(), uuid4()
    monkeypatch.setitem(
        app.dependency_overrides,
        get_current_user,
        lambda: SimpleNamespace(id=user_id, birth_date=BIRTH_DATE),
    )
    order = SimpleNamespace(
        id=uuid4(), showtime_id=showtime_id, hold_id=hold_id, created_at=datetime.now(UTC)
    )
    service.confirm_hold.return_value = order

    response = client.post(f"/showtimes/{showtime_id}/holds/{hold_id}/confirm")

    assert response.status_code == 200
    body = response.json()
    assert datetime.fromisoformat(body.pop("created_at")) == order.created_at
    assert body == {"id": str(order.id), "showtime_id": str(showtime_id), "hold_id": str(hold_id)}
    service.confirm_hold.assert_awaited_once_with(
        user_id=user_id, showtime_id=showtime_id, hold_id=hold_id, user_birthdate=BIRTH_DATE
    )


@pytest.mark.parametrize(
    "error,status_code,detail",
    [
        (SeatHoldNotFound, 404, "Seat hold not found"),
        (ShowtimeNotFound, 404, "Showtime not found"),
        (SeatHoldExpired, 409, "Seat hold expired"),
        (SeatHoldEmpty, 409, "Seat hold has no seats"),
        (AgeConflict, 409, "Film has an age limit"),
        (ShowtimeBookingClosed, 409, "Showtime booking is closed"),
    ],
)
def test_confirmation_maps_domain_errors(showtime_api, error, status_code, detail):
    client, service = showtime_api
    service.confirm_hold.side_effect = error

    response = client.post(f"/showtimes/{uuid4()}/holds/{uuid4()}/confirm")

    assert response.status_code == status_code
    assert response.json() == {"detail": detail}


def test_confirmation_requires_authentication(showtime_api, monkeypatch):
    client, service = showtime_api
    monkeypatch.delitem(app.dependency_overrides, get_current_user)

    async def session():
        yield SimpleNamespace()

    monkeypatch.setitem(app.dependency_overrides, get_session, session)
    response = client.post(f"/showtimes/{uuid4()}/holds/{uuid4()}/confirm")

    assert response.status_code == 401
    service.confirm_hold.assert_not_awaited()


@pytest.mark.parametrize("showtime_id,hold_id", [("invalid", uuid4()), (uuid4(), "invalid")])
def test_confirmation_rejects_invalid_ids(showtime_api, showtime_id, hold_id):
    client, service = showtime_api
    response = client.post(f"/showtimes/{showtime_id}/holds/{hold_id}/confirm")

    assert response.status_code == 422
    service.confirm_hold.assert_not_awaited()
