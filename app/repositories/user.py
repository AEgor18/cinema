from asyncpg import UniqueViolationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import UserAlreadyExists
from app.models.user import User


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
