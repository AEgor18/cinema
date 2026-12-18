from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class OrderRead(BaseModel):
    id: UUID
    showtime_id: UUID
    hold_id: UUID
    created_at: datetime
