from pydantic import BaseModel


class ConfirmEmail(BaseModel):
    token: str
