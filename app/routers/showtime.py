from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, status

from app.dependencies import CurrentAdminDep, CurrentUserDep, ShowtimeServiceDep
from app.exceptions import (
    AgeConflict,
    EmptyHall,
    FilmNotFound,
    HallNotFound,
    IdempotencyKeyConflict,
    InvalidShowtimeSchedule,
    SeatHoldAlreadyConfirmed,
    SeatHoldConflict,
    SeatHoldEmpty,
    SeatHoldExpired,
    SeatHoldNotFound,
    ShowtimeBookingClosed,
    ShowtimeNotFound,
    ShowtimeOverlap,
    ShowtimeSeatIds,
)
from app.models.showtime import Showtime
from app.schemas.order import OrderRead
from app.schemas.seat_hold import SeatHoldRead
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
async def get_seats(service: ShowtimeServiceDep, showtime_id: UUID) -> list[ShowtimeSeatRead]:
    try:
        seats = await service.get_seats_with_availability(showtime_id)
    except ShowtimeNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Showtime not found",
        ) from exc

    return seats


@router.post(
    "/{showtime_id}/holds",
    response_model=SeatHoldRead,
    status_code=status.HTTP_201_CREATED,
)
async def hold_seats(
    user: CurrentUserDep,
    service: ShowtimeServiceDep,
    showtime_id: UUID,
    seat_ids: list[UUID],
    idempotency_key: Annotated[str | None, Header(min_length=1, max_length=128)] = None,
) -> SeatHoldRead:
    try:
        seat_hold = await service.hold_seats(
            user_id=user.id,
            showtime_id=showtime_id,
            seat_ids=seat_ids,
            user_birthdate=user.birth_date,
            idempotency_key=idempotency_key,
        )
    except IdempotencyKeyConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency key was already used for a different request",
        ) from exc
    except ShowtimeNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Showtime not found",
        ) from exc
    except ShowtimeSeatIds as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Showtime ids list cant be empty or include duplicates or include wrong seats",
        ) from exc
    except ShowtimeBookingClosed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Time for booking expired",
        ) from exc
    except SeatHoldConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="One or more seats is booked",
        ) from exc
    except AgeConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Film has an age limit",
        ) from exc

    return SeatHoldRead(
        id=seat_hold.id,
        showtime_id=seat_hold.showtime_id,
        expires_at=seat_hold.expires_at,
        seat_ids=seat_ids,
    )


@router.post(
    "/{showtime_id}/holds/{hold_id}/confirm",
    response_model=OrderRead,
    status_code=status.HTTP_200_OK,
)
async def confirm_hold(
    user: CurrentUserDep, service: ShowtimeServiceDep, showtime_id: UUID, hold_id: UUID
) -> OrderRead:
    try:
        order = await service.confirm_hold(
            user_id=user.id,
            showtime_id=showtime_id,
            hold_id=hold_id,
            user_birthdate=user.birth_date,
        )
    except SeatHoldNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Seat hold not found",
        ) from exc
    except ShowtimeNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Showtime not found",
        ) from exc
    except SeatHoldExpired as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Seat hold expired",
        ) from exc
    except SeatHoldEmpty as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Seat hold has no seats",
        ) from exc
    except ShowtimeBookingClosed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Showtime booking is closed",
        ) from exc
    except AgeConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Film has an age limit",
        ) from exc

    return OrderRead(
        id=order.id,
        showtime_id=order.showtime_id,
        hold_id=order.hold_id,
        created_at=order.created_at,
    )


@router.delete("/{showtime_id}/holds/{hold_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_hold(
    user: CurrentUserDep, service: ShowtimeServiceDep, showtime_id: UUID, hold_id: UUID
) -> None:
    try:
        await service.cancel_hold(user_id=user.id, showtime_id=showtime_id, hold_id=hold_id)
    except SeatHoldNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Seat hold not found",
        ) from exc
    except SeatHoldAlreadyConfirmed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Seat hold is already confirmed",
        ) from exc
