from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

from app.core.email_payload import EmailPayload, EmailPayloadCipher
from app.models.email_verification_outbox import EmailVerificationOutbox
from app.models.email_verification_token import EmailVerificationToken
from app.repositories.email_verification_outbox import EmailVerificationOutboxRepository
from app.repositories.email_verification_token import EmailVerificationTokenRepository


class EmailVerificationTokenService:
    def __init__(
        self,
        repository: EmailVerificationTokenRepository,
        outbox_repository: EmailVerificationOutboxRepository,
        cipher: EmailPayloadCipher,
    ) -> None:
        self._repository = repository
        self._outbox_repository = outbox_repository
        self._cipher = cipher

    async def issue(self, user_id: UUID, address: str) -> None:
        token = token_urlsafe(32)
        token_hash = sha256(token.encode("utf-8")).hexdigest()

        invite = EmailVerificationToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )

        data = await self._repository.add_email_token(invite)
        notice = EmailPayload(recipient=address, token=str(token))
        encrypted = self._cipher.encrypt(notice)

        await self._outbox_repository.add_email_job(
            EmailVerificationOutbox(token_id=data.id, encrypted_payload=encrypted)
        )
