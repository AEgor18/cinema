from datetime import date, datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, PastDate, SecretStr, model_validator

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


class LoginRequest(BaseModel):
    email: EmailStr | None = Field(default=None)
    username: str | None = Field(default=None, min_length=3, max_length=35)
    password: SecretStr = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def require_one_source(self) -> Self:
        if (self.email is None) == (self.username is None):
            raise ValueError("Send only one source")

        return self
