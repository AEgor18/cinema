from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_showtime_service
from app.main import app
from app.models.showtime import Showtime, ShowtimeStatus
from app.services.showtime import ShowtimeService

START = datetime(2030, 1, 1, 10, tzinfo=UTC)
END = START + timedelta(hours=2)


@pytest.fixture
def schedule_api(monkeypatch):
    films = SimpleNamespace(get_active_by_id=AsyncMock(return_value=object()))
    showtimes = SimpleNamespace(get_showtimes_by_film=AsyncMock(return_value=[]))
    service = ShowtimeService(
        showtimes,
        films,
        SimpleNamespace(),
        SimpleNamespace(),
        SimpleNamespace(),
        SimpleNamespace(),
        SimpleNamespace(),
        SimpleNamespace(),
        SimpleNamespace(),
        order_event_box=SimpleNamespace(),
    )
    monkeypatch.setitem(app.dependency_overrides, get_showtime_service, lambda: service)
    client = TestClient(app)
    try:
        yield client, films, showtimes
    finally:
        client.close()


@pytest.mark.parametrize("start,end", [(None, None), (START, None), (None, END), (START, END)])
def test_optional_bounds(schedule_api, start, end):
    client, _, showtimes = schedule_api
    film_id = uuid4()
    params = {
        key: value.isoformat()
        for key, value in {"start_time": start, "end_time": end}.items()
        if value is not None
    }
    response = client.get(f"/films/{film_id}/showtimes", params=params)
    assert response.status_code == 200
    assert response.json() == []
    showtimes.get_showtimes_by_film.assert_awaited_once_with(film_id, start, end)


def test_serializes_showtime(schedule_api):
    client, _, showtimes = schedule_api
    film_id = uuid4()
    item = Showtime(
        id=uuid4(),
        film_id=film_id,
        hall_id=uuid4(),
        starts_at=START,
        ends_at=END,
        hall_available_at=END + timedelta(minutes=30),
        booking_closes_at=START,
        status=ShowtimeStatus.SCHEDULED,
        created_at=START,
    )
    showtimes.get_showtimes_by_film.return_value = [item]
    response = client.get(f"/films/{film_id}/showtimes")
    assert response.status_code == 200
    assert response.json()[0]["id"] == str(item.id)
    assert response.json()[0]["status"] == "scheduled"


@pytest.mark.parametrize("end", [START, START - timedelta(seconds=1)])
def test_invalid_range(schedule_api, end):
    client, _, showtimes = schedule_api
    response = client.get(
        f"/films/{uuid4()}/showtimes",
        params={"start_time": START.isoformat(), "end_time": end.isoformat()},
    )
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    showtimes.get_showtimes_by_film.assert_not_awaited()


def test_missing_timezone(schedule_api):
    client, films, _ = schedule_api
    response = client.get(
        f"/films/{uuid4()}/showtimes", params={"start_time": "2030-01-01T10:00:00"}
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "start_time"]
    films.get_active_by_id.assert_not_awaited()


def test_unavailable_film(schedule_api):
    client, films, showtimes = schedule_api
    films.get_active_by_id.return_value = None
    response = client.get(f"/films/{uuid4()}/showtimes")
    assert response.status_code == 404
    assert response.json() == {"detail": "Film not found"}
    showtimes.get_showtimes_by_film.assert_not_awaited()
