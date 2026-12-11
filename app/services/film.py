from uuid import UUID

from app.adapters.s3_storage import ObjectContent, S3ObjectStorage
from app.exceptions import FilmNotFound
from app.models.film import Film
from app.repositories.films import FilmRepository


class FilmService:
    def __init__(self, repository: FilmRepository, storage: S3ObjectStorage) -> None:
        self._repository = repository
        self._storage = storage

    async def get_active_film_by_id(self, film_id: UUID) -> Film | None:
        return await self._repository.get_active_by_id(film_id)

    async def get_poster(self, film_id: UUID) -> ObjectContent:
        film = await self.get_active_film_by_id(film_id)

        if film is None:
            raise FilmNotFound

        return await self._storage.read(film.poster_object_key)

    async def get_list_films(self, limit: int, offset: int) -> list[Film]:
        return await self._repository.list_active(limit, offset)
