from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from pydantic import AwareDatetime

from app.dependencies import FilmServiceDep, ShowtimeServiceDep
from app.exceptions import FilmNotFound, InvalidShowtimeRange, StorageObjectNotFound
from app.models.showtime import Showtime
from app.schemas.film import FilmRead, to_film_read
from app.schemas.showtime import ShowtimeRead

router = APIRouter(prefix="/films", tags=["Film"])


@router.get("/{film_id}", response_model=FilmRead, status_code=status.HTTP_200_OK)
async def get_movie_by_id(
    service: FilmServiceDep,
    film_id: UUID,
    request: Request,
) -> FilmRead:
    film = await service.get_active_film_by_id(film_id)

    if film is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Film not found")

    poster_url = request.url_for("get_poster", film_id=str(film.id))

    return to_film_read(film, str(poster_url))


@router.get("/{film_id}/poster", response_class=Response, status_code=status.HTTP_200_OK)
async def get_poster(service: FilmServiceDep, film_id: UUID) -> Response:
    try:
        poster = await service.get_poster(film_id)
    except FilmNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Film not found") from exc
    except StorageObjectNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Poster not found",
        ) from exc

    return Response(
        content=poster.content, media_type=poster.content_type, status_code=status.HTTP_200_OK
    )


@router.get("", response_model=list[FilmRead], status_code=status.HTTP_200_OK)
async def get_list_films(
    service: FilmServiceDep,
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[FilmRead]:
    films = await service.get_list_films(limit, offset)
    result = []
    for film in films:
        poster_url = request.url_for("get_poster", film_id=str(film.id))
        result.append(to_film_read(film, str(poster_url)))

    return result


@router.get(
    "/{film_id}/showtimes", response_model=list[ShowtimeRead], status_code=status.HTTP_200_OK
)
async def get_film_showtimes(
    service: ShowtimeServiceDep,
    film_id: UUID,
    start_time: AwareDatetime | None = None,
    end_time: AwareDatetime | None = None,
) -> list[Showtime]:
    try:
        showtimes = await service.get_showtimes(film_id, start_time, end_time)
    except FilmNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Film not found") from exc
    except InvalidShowtimeRange as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Start time must be before end time",
        ) from exc

    return showtimes
