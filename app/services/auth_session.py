from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.core.tokens import create_token, generate_token, hash_token
from app.exceptions import InvalidCredentials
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

    async def refresh(self, token: str) -> GrantTokens | None:
        token_hash = hash_token(token)
        session_id = await self._repository.get_session_id_by_token_hash(token_hash)

        if session_id is None:
            raise InvalidCredentials

        auth_session = await self._repository.get_session_for_update(session_id)

        if auth_session is None:
            raise InvalidCredentials

        now = datetime.now(UTC)

        if auth_session.revoked_at is not None or auth_session.expires_at <= now:
            raise InvalidCredentials

        refresh_token = await self._repository.get_refresh_token(token_hash)

        if refresh_token is None:
            raise InvalidCredentials

        if refresh_token.used_at is not None:
            auth_session.revoked_at = now
            return None

        refresh_token.used_at = now
        new_refresh_token = generate_token()
        new_refresh_token_hash = hash_token(new_refresh_token)

        await self._repository.add_refresh_token(
            RefreshToken(session_id=auth_session.id, token_hash=new_refresh_token_hash)
        )

        new_access_token = create_token(auth_session.user_id, self._signing_key)

        return GrantTokens(access_token=new_access_token, refresh_token=new_refresh_token)

    async def logout(self, token: str) -> None:
        token_hash = hash_token(token)
        auth_session_id = await self._repository.get_session_id_by_token_hash(token_hash)

        if auth_session_id is None:
            return

        auth_session = await self._repository.get_session_for_update(auth_session_id)

        now = datetime.now(UTC)

        if (
            auth_session is None
            or auth_session.revoked_at is not None
            or auth_session.expires_at <= now
        ):
            return

        auth_session.revoked_at = now
