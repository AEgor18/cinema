from pydantic import BaseModel, SecretStr


class ConfirmEmail(BaseModel):
    token: str


class GrantTokens(BaseModel):
    access_token: str
    refresh_token: str


class RefreshToken(BaseModel):
    refresh_token: SecretStr
