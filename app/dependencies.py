from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_email_outbox_settings
from app.core.email_payload import EmailPayloadCipher
from app.repositories.email_verification_outbox import EmailVerificationOutboxRepository
from app.repositories.email_verification_token import EmailVerificationTokenRepository
from app.repositories.user import UserRepository
from app.services.email_confirmation import EmailConfirmationService
from app.services.email_verification_token import EmailVerificationTokenService
from app.services.user import UserService


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    session_factory = request.app.state.session_factory
    async with session_factory.begin() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]


def get_email_verification_token_service(
    session: SessionDep,
) -> EmailVerificationTokenService:
    settings = get_email_outbox_settings()
    cipher = EmailPayloadCipher(settings.outbox_encryption_key.get_secret_value())
    return EmailVerificationTokenService(
        EmailVerificationTokenRepository(session),
        EmailVerificationOutboxRepository(session),
        cipher,
    )


EmailVerificationTokenServiceDep = Annotated[
    EmailVerificationTokenService, Depends(get_email_verification_token_service)
]


def get_user_service(
    session: SessionDep, email_service: EmailVerificationTokenServiceDep
) -> UserService:
    return UserService(UserRepository(session), email_service)


def get_email_confirmation_service(session: SessionDep) -> EmailConfirmationService:
    return EmailConfirmationService(
        UserRepository(session), EmailVerificationTokenRepository(session)
    )


EmailConfirmationServiceDep = Annotated[
    EmailConfirmationService, Depends(get_email_confirmation_service)
]

UserServiceDep = Annotated[UserService, Depends(get_user_service)]
