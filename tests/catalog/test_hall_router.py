from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_hall_service
from app.main import app
from app.models.hall import Hall
from app.models.seat import Seat, SeatType
from app.services.hall import HallService


@pytest.fixture
def hall_api(monkeypatch):
    halls = SimpleNamespace(get_active_by_id=AsyncMock())
    seats = SimpleNamespace(get_list_active=AsyncMock())
    service = HallService(halls, seats)
    monkeypatch.setitem(app.dependency_overrides, get_hall_service, lambda: service)
    client = TestClient(app)
    try:
        yield client, halls, seats
    finally:
        client.close()


def test_get_hall_serializes_orm_public_fields(hall_api):
    client, halls, seats = hall_api
    hall = Hall(id=uuid4(), name="Hall 1", is_active=True)
    halls.get_active_by_id.return_value = hall
    response = client.get(f"/halls/{hall.id}")
    assert response.status_code == 200
    assert response.json() == {"id": str(hall.id), "name": hall.name}
    halls.get_active_by_id.assert_awaited_once_with(hall.id)
    seats.get_list_active.assert_not_awaited()


@pytest.mark.parametrize("empty", [True, False])
def test_get_seats_serializes_orm_and_preserves_order(hall_api, empty):
    client, halls, seats = hall_api
    hall_id = uuid4()
    halls.get_active_by_id.return_value = Hall(id=hall_id, name="Hall")
    items = (
        []
        if empty
        else [
            Seat(
                id=uuid4(),
                hall_id=hall_id,
                row_number=1,
                seat_number=number,
                seat_type=kind,
                is_active=True,
            )
            for number, kind in [(2, SeatType.STANDARD), (10, SeatType.VIP)]
        ]
    )
    seats.get_list_active.return_value = items
    response = client.get(f"/halls/{hall_id}/seats")
    assert response.status_code == 200
    assert response.json() == [
        {
            "id": str(seat.id),
            "row_number": 1,
            "seat_number": seat.seat_number,
            "seat_type": seat.seat_type.value,
        }
        for seat in items
    ]
    halls.get_active_by_id.assert_awaited_once_with(hall_id)
    seats.get_list_active.assert_awaited_once_with(hall_id)


@pytest.mark.parametrize("suffix", ["", "/seats"])
def test_unavailable_hall_returns_404(hall_api, suffix):
    client, halls, seats = hall_api
    halls.get_active_by_id.return_value = None
    response = client.get(f"/halls/{uuid4()}{suffix}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Hall not found"}
    seats.get_list_active.assert_not_awaited()


@pytest.mark.parametrize("suffix", ["", "/seats"])
def test_invalid_hall_id_returns_422(hall_api, suffix):
    client, halls, seats = hall_api
    response = client.get(f"/halls/invalid{suffix}")
    assert response.status_code == 422
    halls.get_active_by_id.assert_not_awaited()
    seats.get_list_active.assert_not_awaited()
