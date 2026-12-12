from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.dependencies import CurrentAdminDep, ShowtimeServiceDep
from app.exceptions import (
    EmptyHall,
    FilmNotFound,
    HallNotFound,
    InvalidShowtimeSchedule,
    ShowtimeNotFound,
    ShowtimeOverlap,
)
from app.models.showtime import Showtime
from app.models.showtime_seat import ShowtimeSeat
from app.schemas.showtime import ShowtimeCreate, ShowtimeRead
from app.schemas.showtime_seat import ShowtimeSeatRead

router = APIRouter(prefix="/showtimes", tags=["Showtime"])


@router.post("", response_model=ShowtimeRead, status_code=status.HTTP_201_CREATED)
async def create_showtime(
    _admin: CurrentAdminDep, service: ShowtimeServiceDep, data: ShowtimeCreate
) -> Showtime:
    try:
        showtime = await service.create(data)
    except FilmNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Film not found",
        ) from exc
    except HallNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hall not found",
        ) from exc
    except ShowtimeOverlap as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Showtime is not available at this time",
        ) from exc
    except InvalidShowtimeSchedule as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid showtime schedule",
        ) from exc
    except EmptyHall as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Hall has no active seats",
        ) from exc

    return showtime


@router.get("/{showtime_id}", response_model=ShowtimeRead, status_code=status.HTTP_200_OK)
async def get_showtime(service: ShowtimeServiceDep, showtime_id: UUID) -> Showtime:
    try:
        showtime = await service.get_by_id(showtime_id)
    except ShowtimeNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Showtime not found",
        ) from exc

    return showtime


@router.get(
    "/{showtime_id}/seats", response_model=list[ShowtimeSeatRead], status_code=status.HTTP_200_OK
)
async def get_seats(service: ShowtimeServiceDep, showtime_id: UUID) -> list[ShowtimeSeat]:
    try:
        seats = await service.get_seats(showtime_id)
    except ShowtimeNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Showtime not found",
        ) from exc

    return seats
