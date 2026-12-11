from uuid import UUID

from pydantic import BaseModel, HttpUrl

from app.models.film import Film


class FilmRead(BaseModel):
    id: UUID
    title: str
    description: str | None
    duration_minutes: int
    minimum_age: int
    poster_url: HttpUrl


class FilmPoster(BaseModel):
    poster_url: HttpUrl


def to_film_read(film: Film, poster_url: str) -> FilmRead:
    return FilmRead(
        id=film.id,
        title=film.title,
        description=film.description,
        duration_minutes=film.duration_minutes,
        minimum_age=film.minimum_age,
        poster_url=HttpUrl(poster_url),
    )
