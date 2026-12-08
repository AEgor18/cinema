from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.core.tokens import create_token, generate_token, hash_token
from app.models.auth_session import AuthSession
from app.models.refresh_token import RefreshToken
from app.repositories.auth_session import AuthSessionRepository
from app.schemas.token import GrantTokens
from app.schemas.user import LoginRequest
from app.services.user import UserService


class AuthSessionService:
    def __init__(
        self, repository: AuthSessionRepository, user_service: UserService, signing_key: str
    ) -> None:
        self._repository = repository
        self._user_service = user_service
        self._signing_key = signing_key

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

    async def login(self, request: LoginRequest) -> GrantTokens:
        user = await self._user_service.verify_user(request)
        refresh_token = await self.issue(user.id)
        access_token = create_token(user.id, self._signing_key)

        return GrantTokens(access_token=access_token, refresh_token=refresh_token)
