from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.ticket import TicketRead


class OrderRead(BaseModel):
    id: UUID
    showtime_id: UUID
    hold_id: UUID
    created_at: datetime


class FullOrderRead(BaseModel):
    order_id: UUID
    showtime_id: UUID
    hold_id: UUID
    created_at: datetime
    tickets: list[TicketRead]
