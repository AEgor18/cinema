from datetime import datetime
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.models.showtime import ShowtimeStatus


class ShowtimeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    film_id: UUID
    hall_id: UUID
    starts_at: AwareDatetime
    booking_closes_at: AwareDatetime
    standard_price_rub: int = Field(ge=1, le=2_147_483_647, strict=True)
    vip_price_rub: int = Field(ge=1, le=2_147_483_647, strict=True)


class ShowtimeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    film_id: UUID
    hall_id: UUID
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    hall_available_at: AwareDatetime
    booking_closes_at: AwareDatetime
    status: ShowtimeStatus
    created_at: datetime
