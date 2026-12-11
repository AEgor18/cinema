from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.dependencies import HallServiceDep
from app.exceptions import HallNotFound
from app.models.hall import Hall
from app.models.seat import Seat
from app.schemas.hall import HallRead
from app.schemas.seat import SeatRead

router = APIRouter(prefix="/halls", tags=["Hall"])


@router.get("/{hall_id}", response_model=HallRead, status_code=status.HTTP_200_OK)
async def get_hall(service: HallServiceDep, hall_id: UUID) -> Hall:
    try:
        hall = await service.get_hall(hall_id)
    except HallNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hall not found") from exc

    return hall


@router.get("/{hall_id}/seats", response_model=list[SeatRead], status_code=status.HTTP_200_OK)
async def get_seats(service: HallServiceDep, hall_id: UUID) -> list[Seat]:
    try:
        seats = await service.get_seats(hall_id)
    except HallNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hall not found") from exc

    return seats
