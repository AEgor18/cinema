from datetime import datetime, timedelta
from uuid import UUID, uuid7

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.email_verification_outbox import EmailVerificationOutbox
from app.models.email_verification_token import EmailVerificationToken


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

    async def claim_ready(
        self, *, now: datetime, limit: int, reservation_for: timedelta
    ) -> list[EmailVerificationOutbox]:
        stmt = (
            select(EmailVerificationOutbox)
            .where(
                EmailVerificationOutbox.available_at <= now,
                EmailVerificationOutbox.sent_at.is_(None),
                or_(
                    EmailVerificationOutbox.reserved_until.is_(None),
                    EmailVerificationOutbox.reserved_until <= now,
                ),
            )
            .order_by(EmailVerificationOutbox.available_at, EmailVerificationOutbox.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )

        valid_grant = (
            select(EmailVerificationToken.id)
            .where(
                EmailVerificationOutbox.token_id == EmailVerificationToken.id,
                EmailVerificationToken.expires_at > now,
            )
            .exists()
        )

        stmt = stmt.where(valid_grant)
        jobs = list(await self._session.scalars(stmt))

        reservation_id = uuid7()
        reserved_until = now + reservation_for

        for job in jobs:
            job.reservation_id = reservation_id
            job.reserved_until = reserved_until

        await self._session.flush()

        return jobs

    async def mark_sent(self, *, job_id: UUID, reservation_id: UUID, now: datetime) -> bool:
        stmt = (
            update(EmailVerificationOutbox)
            .where(
                EmailVerificationOutbox.id == job_id,
                EmailVerificationOutbox.reservation_id == reservation_id,
                EmailVerificationOutbox.sent_at.is_(None),
                EmailVerificationOutbox.reserved_until > now,
            )
            .values(sent_at=now, reservation_id=None, reserved_until=None)
            .returning(EmailVerificationOutbox.id)
        )

        result = await self._session.scalar(stmt)

        return result is not None

    async def schedule_retry(
        self, *, job_id: UUID, reservation_id: UUID, now: datetime, retry_at: datetime
    ) -> bool:
        stmt = (
            update(EmailVerificationOutbox)
            .where(
                EmailVerificationOutbox.id == job_id,
                EmailVerificationOutbox.reservation_id == reservation_id,
                EmailVerificationOutbox.sent_at.is_(None),
                EmailVerificationOutbox.reserved_until > now,
            )
            .values(
                available_at=retry_at,
                attempts=EmailVerificationOutbox.attempts + 1,
                reservation_id=None,
                reserved_until=None,
            )
        ).returning(EmailVerificationOutbox.id)

        result = await self._session.scalar(stmt)

        return result is not None
