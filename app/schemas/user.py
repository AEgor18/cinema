from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, PastDate, SecretStr

from app.models.user import UserStatus


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=35)
    email: EmailStr
    password: SecretStr = Field(min_length=8, max_length=128)
    birth_date: PastDate


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    username: str
    status: UserStatus
    birth_date: date
    created_at: datetime
