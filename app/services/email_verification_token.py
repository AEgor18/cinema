from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

from app.models.email_verification_token import EmailVerificationToken
from app.repositories.email_verification_token import EmailVerificationTokenRepository


class EmailVerificationTokenService:
    def __init__(self, repository: EmailVerificationTokenRepository) -> None:
        self._repository = repository

    async def issue(self, user_id: UUID) -> str:
        token = token_urlsafe(32)
        token_hash = sha256(token.encode("utf-8")).hexdigest()

        invite = EmailVerificationToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )

        await self._repository.add_email_token(invite)
        return token
