from uuid import uuid7

import pytest
from pydantic import ValidationError

from app.schemas.film import FilmRead


@pytest.fixture
def public_film_data() -> dict:
    return {
        "id": uuid7(),
        "title": "Test Film",
        "description": None,
        "duration_minutes": 100,
        "minimum_age": 0,
        "poster_url": "http://localhost:9000/posters/test.webp?X-Amz-Credential=key%2Fscope",
    }


def test_film_read_serializes_public_fields(public_film_data) -> None:
    film = FilmRead.model_validate(
        {**public_film_data, "poster_object_key": "film-posters/test.webp"}
    )

    response = film.model_dump(mode="json")

    assert response == {**public_film_data, "id": str(public_film_data["id"])}


@pytest.mark.parametrize("poster_url", [None, "film-posters/test.webp", "s3://posters/test.webp"])
def test_film_read_rejects_unusable_poster_urls(public_film_data, poster_url: str | None) -> None:
    with pytest.raises(ValidationError) as error:
        FilmRead.model_validate({**public_film_data, "poster_url": poster_url})

    assert error.value.errors(include_input=False)[0]["loc"] == ("poster_url",)


def test_film_read_requires_poster_url(public_film_data) -> None:
    del public_film_data["poster_url"]

    with pytest.raises(ValidationError) as error:
        FilmRead.model_validate(public_film_data)

    (issue,) = error.value.errors(include_input=False)
    assert issue["loc"] == ("poster_url",)
    assert issue["type"] == "missing"
