from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class SeatHoldRead(BaseModel):
    id: UUID
    showtime_id: UUID
    expires_at: datetime
    seat_ids: list[UUID]
