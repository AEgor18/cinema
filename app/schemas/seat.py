from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.seat import SeatType


class SeatRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    row_number: int
    seat_number: int
    seat_type: SeatType
