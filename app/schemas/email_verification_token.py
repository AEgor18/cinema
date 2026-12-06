from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class EmailVerificationTokenCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    token_hash: str
    expires_at: datetime
