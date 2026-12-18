from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.seat import SeatType


class ShowtimeSeatRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    showtime_id: UUID
    seat_id: UUID
    row_number: int
    seat_number: int
    seat_type: SeatType
    price_rub: int
    is_available: bool
