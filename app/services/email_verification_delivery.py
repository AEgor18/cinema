from datetime import timedelta
from typing import Protocol

from app.core.email_payload import EmailPayloadCipher
from app.exceptions import TemporaryEmailDeliveryError
from app.repositories.email_verification_outbox import EmailVerificationOutboxRepository
from app.repositories.email_verification_token import EmailVerificationTokenRepository


class VerificationEmailSender(Protocol):
    async def send_verification(self, *, recipient: str, token: str) -> None: ...


class EmailVerificationDeliveryService:
    def __init__(
        self,
        session_factory,
        clock,
        cipher: EmailPayloadCipher,
        sender: VerificationEmailSender,
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock
        self._cipher = cipher
        self._sender = sender

    async def run_once(self) -> bool:
        async with self._session_factory.begin() as session:
            email_outbox_repository = EmailVerificationOutboxRepository(session)

            jobs = await email_outbox_repository.claim_ready(
                now=self._clock(), limit=1, reservation_for=timedelta(minutes=15)
            )

        if not jobs:
            return False

        (job,) = jobs

        reservation_id = job.reservation_id
        if reservation_id is None:
            raise RuntimeError("Claimed export has no reservation ID")

        payload = self._cipher.decrypt(job.encrypted_payload)

        async with self._session_factory() as session:
            expires_at = await EmailVerificationTokenRepository(session).get_expired(job.token_id)

            if expires_at is None or expires_at <= self._clock():
                return False

        try:
            await self._sender.send_verification(recipient=payload.recipient, token=payload.token)
        except TemporaryEmailDeliveryError:
            async with self._session_factory.begin() as session:
                failed_at = self._clock()
                email_outbox_repository = EmailVerificationOutboxRepository(session)
                await email_outbox_repository.schedule_retry(
                    job_id=job.id,
                    reservation_id=reservation_id,
                    now=failed_at,
                    retry_at=failed_at + timedelta(seconds=15),
                )

            return False

        async with self._session_factory.begin() as session:
            email_outbox_repository = EmailVerificationOutboxRepository(session)
            return await email_outbox_repository.mark_sent(
                job_id=job.id, reservation_id=reservation_id, now=self._clock()
            )
