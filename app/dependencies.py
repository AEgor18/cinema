from collections.abc import AsyncIterator
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.s3_storage import S3ObjectStorage
from app.core.config import get_auth_settings, get_email_outbox_settings
from app.core.email_payload import EmailPayloadCipher
from app.core.tokens import verify_token
from app.models.user import User, UserRole, UserStatus
from app.repositories.auth_session import AuthSessionRepository
from app.repositories.email_verification_outbox import EmailVerificationOutboxRepository
from app.repositories.email_verification_token import EmailVerificationTokenRepository
from app.repositories.film import FilmRepository
from app.repositories.hall import HallRepository
from app.repositories.order import OrderRepository
from app.repositories.order_event_outbox import OrderEventOutboxRepository
from app.repositories.seat import SeatRepository
from app.repositories.seat_hold import SeatHoldRepository
from app.repositories.seat_hold_request import SeatHoldRequestRepository
from app.repositories.showtime import ShowtimeRepository
from app.repositories.showtime_seat import ShowtimeSeatRepository
from app.repositories.ticket import TicketRepository
from app.repositories.user import UserRepository
from app.services.auth_session import AuthSessionService
from app.services.email_confirmation import EmailConfirmationService
from app.services.email_verification_token import EmailVerificationTokenService
from app.services.film import FilmService
from app.services.hall import HallService
from app.services.showtime import ShowtimeService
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


UserServiceDep = Annotated[UserService, Depends(get_user_service)]


def get_auth_session_service(
    session: SessionDep, user_service: UserServiceDep
) -> AuthSessionService:
    auth_session_settings = get_auth_settings()

    return AuthSessionService(
        AuthSessionRepository(session),
        user_service,
        auth_session_settings.jwt_signing_key.get_secret_value(),
    )


AuthSessionServiceDep = Annotated[AuthSessionService, Depends(get_auth_session_service)]


EmailConfirmationServiceDep = Annotated[
    EmailConfirmationService, Depends(get_email_confirmation_service)
]

bearer = HTTPBearer(auto_error=False)
BearerDep = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(credentials: BearerDep, session: SessionDep) -> User:
    if credentials is None:
        raise unauthorized()

    auth_session_settings = get_auth_settings()

    try:
        user_id = verify_token(
            credentials.credentials, auth_session_settings.jwt_signing_key.get_secret_value()
        )
    except (ValueError, jwt.InvalidTokenError) as exc:
        raise unauthorized() from exc

    user_repository = UserRepository(session)
    user = await user_repository.get_user_by_id(user_id)

    if user is None or user.status is not UserStatus.ACTIVE:
        raise unauthorized()

    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def get_s3_object_storage(request: Request) -> S3ObjectStorage:
    return request.app.state.s3_object_storage


S3ObjectStorageDep = Annotated[S3ObjectStorage, Depends(get_s3_object_storage)]


def get_film_service(session: SessionDep, storage: S3ObjectStorageDep) -> FilmService:
    return FilmService(FilmRepository(session), storage)


FilmServiceDep = Annotated[FilmService, Depends(get_film_service)]


def get_hall_service(session: SessionDep) -> HallService:
    return HallService(HallRepository(session), SeatRepository(session))


HallServiceDep = Annotated[HallService, Depends(get_hall_service)]


def get_showtime_service(session: SessionDep) -> ShowtimeService:
    return ShowtimeService(
        ShowtimeRepository(session),
        FilmRepository(session),
        HallRepository(session),
        ShowtimeSeatRepository(session),
        SeatRepository(session),
        SeatHoldRepository(session),
        OrderRepository(session),
        TicketRepository(session),
        SeatHoldRequestRepository(session),
        OrderEventOutboxRepository(session),
    )


ShowtimeServiceDep = Annotated[ShowtimeService, Depends(get_showtime_service)]


def get_current_admin(current_user: CurrentUserDep) -> User:
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )

    return current_user


CurrentAdminDep = Annotated[User, Depends(get_current_admin)]
