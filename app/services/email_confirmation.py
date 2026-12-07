from datetime import UTC, datetime
from hashlib import sha256

from app.exceptions import ConfirmReject
from app.repositories.email_verification_token import EmailVerificationTokenRepository
from app.repositories.user import UserRepository


class EmailConfirmationService:
    def __init__(
        self, user_repository: UserRepository, token_repository: EmailVerificationTokenRepository
    ) -> None:
        self._user_repository = user_repository
        self._token_repository = token_repository

    async def confirm(self, token: str) -> None:
        now = datetime.now(UTC)
        token_hash = sha256(token.encode("utf-8")).hexdigest()

        user_id = await self._token_repository.consume(token_hash=token_hash, now=now)

        if user_id is None:
            raise ConfirmReject

        if not await self._user_repository.activate_user(user_id=user_id, now=now):
            raise ConfirmReject
