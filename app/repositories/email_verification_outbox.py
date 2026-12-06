from sqlalchemy.ext.asyncio import AsyncSession

from app.models.email_verification_outbox import EmailVerificationOutbox


class EmailVerificationOutboxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_email_job(self, job: EmailVerificationOutbox) -> EmailVerificationOutbox:
        self._session.add(job)
        await self._session.flush()

        return job
