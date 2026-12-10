from uuid import UUID

from pydantic import BaseModel, HttpUrl


class FilmRead(BaseModel):
    id: UUID
    title: str
    description: str | None
    duration_minutes: int
    minimum_age: int
    poster_url: HttpUrl
