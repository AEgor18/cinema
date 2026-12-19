from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class TicketRead(BaseModel):
    id: UUID
    row_number: int
    seat_number: int
    order_id: UUID
    showtime_seat_id: UUID
    showtime_id: UUID
    price_rub: int
    created_at: datetime
