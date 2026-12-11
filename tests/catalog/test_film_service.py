import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.adapters.s3_storage import ObjectContent
from app.exceptions import FilmNotFound
from app.services.film import FilmService


def test_get_poster_reads_key_of_active_film():
    film_id = uuid4()
    film = SimpleNamespace(is_active=True, poster_object_key="films/poster.png")
    repository = SimpleNamespace(get_active_by_id=AsyncMock(return_value=film))
    expected = ObjectContent(b"image", "image/png")
    storage = SimpleNamespace(read=AsyncMock(return_value=expected))

    result = asyncio.run(FilmService(repository, storage).get_poster(film_id))

    assert result is expected
    repository.get_active_by_id.assert_awaited_once_with(film_id)
    storage.read.assert_awaited_once_with("films/poster.png")


def test_get_poster_rejects_unavailable_film_without_reading_storage():
    repository = SimpleNamespace(get_active_by_id=AsyncMock(return_value=None))
    storage = SimpleNamespace(read=AsyncMock())

    with pytest.raises(FilmNotFound):
        asyncio.run(FilmService(repository, storage).get_poster(uuid4()))

    storage.read.assert_not_awaited()


def test_get_poster_preserves_storage_failure():
    film = SimpleNamespace(is_active=True, poster_object_key="poster")
    repository = SimpleNamespace(get_active_by_id=AsyncMock(return_value=film))
    failure = OSError("storage unavailable")
    storage = SimpleNamespace(read=AsyncMock(side_effect=failure))

    with pytest.raises(OSError) as error:
        asyncio.run(FilmService(repository, storage).get_poster(uuid4()))

    assert error.value is failure
