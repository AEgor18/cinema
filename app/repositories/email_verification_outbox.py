from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.email_verification_outbox import EmailVerificationOutbox


class EmailVerificationOutboxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_email_job(self, job: EmailVerificationOutbox) -> EmailVerificationOutbox:
        self._session.add(job)
        await self._session.flush()

        return job

    async def list_ready(self, *, now: datetime, limit: int) -> list[EmailVerificationOutbox]:
        stmt = (
            select(EmailVerificationOutbox)
            .where(
                EmailVerificationOutbox.sent_at.is_(None),
                EmailVerificationOutbox.available_at <= now,
            )
            .order_by(EmailVerificationOutbox.available_at, EmailVerificationOutbox.id)
            .limit(limit)
        )

        result = await self._session.scalars(stmt)
        return list(result)
