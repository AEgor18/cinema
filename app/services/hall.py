from uuid import UUID

from app.exceptions import HallNotFound
from app.models.hall import Hall
from app.models.seat import Seat
from app.repositories.hall import HallRepository
from app.repositories.seat import SeatRepository


class HallService:
    def __init__(self, hall_repository: HallRepository, seat_repository: SeatRepository) -> None:
        self._hall_repository = hall_repository
        self._seat_repository = seat_repository

    async def get_hall(self, hall_id: UUID) -> Hall:
        hall = await self._hall_repository.get_active_by_id(hall_id)

        if hall is None:
            raise HallNotFound

        return hall

    async def get_seats(self, hall_id: UUID) -> list[Seat]:
        await self.get_hall(hall_id)

        return await self._seat_repository.get_list_active(hall_id)
