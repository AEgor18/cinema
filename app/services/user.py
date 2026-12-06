import asyncio

from app.core.security import hash_password
from app.exceptions import UserAlreadyExists
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate
from app.services.email_verification_token import EmailVerificationTokenService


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
