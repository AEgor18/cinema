import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.exceptions import HallNotFound
from app.services.hall import HallService


def test_get_hall_returns_active_hall():
    hall = SimpleNamespace(id=uuid4())
    halls = SimpleNamespace(get_active_by_id=AsyncMock(return_value=hall))
    seats = SimpleNamespace(get_list_active=AsyncMock())
    assert asyncio.run(HallService(halls, seats).get_hall(hall.id)) is hall
    halls.get_active_by_id.assert_awaited_once_with(hall.id)
    seats.get_list_active.assert_not_awaited()


@pytest.mark.parametrize("method", ["get_hall", "get_seats"])
def test_missing_hall_raises_without_querying_seats(method):
    halls = SimpleNamespace(get_active_by_id=AsyncMock(return_value=None))
    seats = SimpleNamespace(get_list_active=AsyncMock())
    service = HallService(halls, seats)
    with pytest.raises(HallNotFound):
        asyncio.run(getattr(service, method)(uuid4()))
    seats.get_list_active.assert_not_awaited()


@pytest.mark.parametrize("items", [[], [SimpleNamespace(id=uuid4())]])
def test_get_seats_checks_hall_before_reading_seats(items):
    hall_id = uuid4()
    halls = SimpleNamespace(get_active_by_id=AsyncMock(return_value=SimpleNamespace(id=hall_id)))

    async def read_seats(received_id):
        halls.get_active_by_id.assert_awaited_once_with(hall_id)
        assert received_id == hall_id
        return items

    seats = SimpleNamespace(get_list_active=AsyncMock(side_effect=read_seats))
    assert asyncio.run(HallService(halls, seats).get_seats(hall_id)) is items
    seats.get_list_active.assert_awaited_once_with(hall_id)
