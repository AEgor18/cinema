from datetime import datetime
from uuid import UUID

from asyncpg import UniqueViolationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import UserAlreadyExists
from app.models.user import User, UserStatus


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_user(self, user: User) -> User:
        self._session.add(user)

        try:
            await self._session.flush()
        except IntegrityError as exc:
            error = exc.driver_exception
            if isinstance(error, UniqueViolationError) and error.constraint_name in {
                "users_email_key",
                "users_username_key",
            }:
                raise UserAlreadyExists from exc
            raise

        return user

    async def get_by_username(self, username: str) -> User | None:
        stmt = select(User).where(User.username == username)
        return await self._session.scalar(stmt)

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.lower())
        return await self._session.scalar(stmt)

    async def activate_user(self, *, user_id: UUID, now: datetime) -> bool:
        stmt = (
            update(User)
            .where(User.id == user_id, User.status == UserStatus.PENDING)
            .values(status=UserStatus.ACTIVE, email_verified_at=now)
            .returning(User.id)
        )

        result = await self._session.scalar(stmt)

        return result is not None

    async def get_user_by_id(self, user_id: UUID) -> User | None:
        stmt = select(User).where(User.id == user_id)
        result = await self._session.scalar(stmt)

        return result
