from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.email_verification_token import EmailVerificationToken


class EmailVerificationTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_email_token(self, data: EmailVerificationToken) -> EmailVerificationToken:
        self._session.add(data)

        await self._session.flush()
        return data

    async def get_expired(self, token_id: UUID) -> datetime | None:
        stmt = select(EmailVerificationToken.expires_at).where(
            EmailVerificationToken.id == token_id
        )

        return await self._session.scalar(stmt)
