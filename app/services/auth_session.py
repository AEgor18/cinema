from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.core.tokens import generate_token, hash_token
from app.models.auth_session import AuthSession
from app.models.refresh_token import RefreshToken
from app.repositories.auth_session import AuthSessionRepository


class AuthSessionService:
    def __init__(self, repository: AuthSessionRepository) -> None:
        self._repository = repository

    async def issue(self, user_id: UUID) -> str:
        now = datetime.now(UTC)
        expires_at = now + timedelta(days=30)

        auth_session = await self._repository.add_session(
            AuthSession(user_id=user_id, expires_at=expires_at)
        )

        token = generate_token()
        token_hash = hash_token(token)

        await self._repository.add_refresh_token(
            RefreshToken(
                session_id=auth_session.id,
                token_hash=token_hash,
            )
        )

        return token
