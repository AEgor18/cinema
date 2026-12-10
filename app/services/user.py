import asyncio

from app.core.security import hash_password, verify_password
from app.exceptions import InvalidCredentials, UserAlreadyExists
from app.models.user import User, UserStatus
from app.repositories.user import UserRepository
from app.schemas.user import LoginRequest, UserCreate
from app.services.email_verification_token import EmailVerificationTokenService

DUMMY_PASSWORD = "dummy-password"
hash = hash_password(DUMMY_PASSWORD)


class UserService:
    def __init__(
        self, repository: UserRepository, email_service: EmailVerificationTokenService
    ) -> None:
        self._repository = repository
        self._email_service = email_service

    async def create_user(self, data: UserCreate) -> User:
        existing_email = await self._repository.get_by_email(data.email)
        existing_username = await self._repository.get_by_username(data.username)

        if existing_email is not None or existing_username is not None:
            raise UserAlreadyExists

        password = data.password.get_secret_value()
        hashed_password = await asyncio.to_thread(hash_password, password)

        user = User(
            username=data.username,
            password_hash=hashed_password,
            email=data.email.lower(),
            birth_date=data.birth_date,
        )

        user = await self._repository.add_user(user)
        await self._email_service.issue(user_id=user.id, address=user.email)

        return user

    async def verify_user(self, data: LoginRequest) -> User:
        if data.email is not None:
            user = await self._repository.get_by_email(data.email)
        if data.username is not None:
            user = await self._repository.get_by_username(data.username)

        if user is None:
            await asyncio.to_thread(verify_password, data.password.get_secret_value(), hash)
            raise InvalidCredentials

        if not await asyncio.to_thread(
            verify_password, data.password.get_secret_value(), user.password_hash
        ):
            raise InvalidCredentials

        if user.status is not UserStatus.ACTIVE:
            raise InvalidCredentials

        return user
