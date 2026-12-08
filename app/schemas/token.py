from pydantic import BaseModel


class ConfirmEmail(BaseModel):
    token: str


class GrantTokens(BaseModel):
    access_token: str
    refresh_token: str
