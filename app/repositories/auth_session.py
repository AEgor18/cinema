from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth_session import AuthSession
from app.models.refresh_token import RefreshToken


class AuthSessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_session(self, auth_session: AuthSession) -> AuthSession:
        self._session.add(auth_session)
        await self._session.flush()

        return auth_session

    async def add_refresh_token(self, refresh_token: RefreshToken) -> RefreshToken:
        self._session.add(refresh_token)
        await self._session.flush()

        return refresh_token

    async def get_session_id_by_token_hash(self, token_hash: str) -> UUID | None:
        stmt = select(RefreshToken.session_id).where(RefreshToken.token_hash == token_hash)
        return await self._session.scalar(stmt)

    async def get_session_for_update(self, session_id: UUID) -> AuthSession | None:
        stmt = select(AuthSession).where(AuthSession.id == session_id).with_for_update()
        result = await self._session.scalar(stmt)

        return result

    async def get_refresh_token(self, token_hash: str) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        result = await self._session.scalar(stmt)

        return result
