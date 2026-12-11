from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.adapters.s3_storage import ObjectContent
from app.dependencies import get_film_service
from app.exceptions import StorageObjectNotFound
from app.main import app
from app.services.film import FilmService


@pytest.fixture
def film_api(monkeypatch):
    repository = SimpleNamespace(get_active_by_id=AsyncMock(), list_active=AsyncMock())
    storage = SimpleNamespace(read=AsyncMock())
    service = FilmService(repository, storage)
    monkeypatch.setitem(app.dependency_overrides, get_film_service, lambda: service)
    # Without entering the context manager, lifespan and external clients stay unused.
    client = TestClient(app)
    try:
        yield client, repository, storage
    finally:
        client.close()


def test_film_details_build_poster_url_without_reading_storage(film_api):
    client, repository, storage = film_api
    film_id = uuid4()
    repository.get_active_by_id.return_value = SimpleNamespace(
        id=film_id,
        title="Example",
        description=None,
        duration_minutes=100,
        minimum_age=12,
        poster_object_key="private/key",
    )
    response = client.get(f"/films/{film_id}")
    assert response.status_code == 200
    assert response.json() == {
        "id": str(film_id),
        "title": "Example",
        "description": None,
        "duration_minutes": 100,
        "minimum_age": 12,
        "poster_url": f"http://testserver/films/{film_id}/poster",
    }
    repository.get_active_by_id.assert_awaited_once_with(film_id)
    storage.read.assert_not_awaited()


@pytest.mark.parametrize(
    "params, expected",
    [({}, (20, 0)), ({"limit": 1, "offset": 3}, (1, 3)), ({"limit": 100}, (100, 0))],
)
def test_list_films_accepts_pagination_and_empty_results(film_api, params, expected):
    client, repository, storage = film_api
    repository.list_active.return_value = []
    response = client.get("/films", params=params)
    assert response.status_code == 200
    assert response.json() == []
    repository.list_active.assert_awaited_once_with(*expected)
    storage.read.assert_not_awaited()


def test_list_films_preserves_order_and_builds_public_urls(film_api):
    client, repository, storage = film_api
    ids = [uuid4(), uuid4()]
    repository.list_active.return_value = [
        SimpleNamespace(
            id=film_id,
            title="Same title",
            description=None,
            duration_minutes=90,
            minimum_age=0,
            poster_object_key="private/key",
        )
        for film_id in ids
    ]
    response = client.get("/films")
    assert response.status_code == 200
    assert response.json() == [
        {
            "id": str(film_id),
            "title": "Same title",
            "description": None,
            "duration_minutes": 90,
            "minimum_age": 0,
            "poster_url": f"http://testserver/films/{film_id}/poster",
        }
        for film_id in ids
    ]
    storage.read.assert_not_awaited()


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": -1},
        {"limit": 101},
        {"limit": "abc"},
        {"limit": "1.5"},
        {"offset": -1},
        {"offset": "abc"},
        {"offset": "1.5"},
    ],
)
def test_list_films_rejects_invalid_pagination(film_api, params):
    client, repository, storage = film_api
    response = client.get("/films", params=params)
    assert response.status_code == 422
    repository.list_active.assert_not_awaited()
    storage.read.assert_not_awaited()


@pytest.mark.parametrize("suffix", ["", "/poster"])
def test_unavailable_film_returns_404(film_api, suffix):
    client, repository, storage = film_api
    repository.get_active_by_id.return_value = None
    response = client.get(f"/films/{uuid4()}{suffix}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Film not found"}
    storage.read.assert_not_awaited()


def test_poster_returns_image_bytes_and_content_type(film_api):
    client, repository, storage = film_api
    repository.get_active_by_id.return_value = SimpleNamespace(poster_object_key="poster")
    storage.read.return_value = ObjectContent(b"\x89PNG\r\n\x1a\n", "image/png")
    response = client.get(f"/films/{uuid4()}/poster")
    assert response.status_code == 200
    assert response.content == b"\x89PNG\r\n\x1a\n"
    assert response.headers["content-type"] == "image/png"
    storage.read.assert_awaited_once_with("poster")


def test_missing_poster_returns_404_without_storage_key(film_api):
    client, repository, storage = film_api
    repository.get_active_by_id.return_value = SimpleNamespace(poster_object_key="private/key")
    storage.read.side_effect = StorageObjectNotFound("private/key")
    response = client.get(f"/films/{uuid4()}/poster")
    assert response.status_code == 404
    assert response.json() == {"detail": "Poster not found"}


@pytest.mark.parametrize("suffix", ["", "/poster"])
def test_invalid_film_id_returns_422(film_api, suffix):
    client, repository, storage = film_api
    response = client.get(f"/films/invalid{suffix}")
    assert response.status_code == 422
    repository.get_active_by_id.assert_not_awaited()
    storage.read.assert_not_awaited()
