from datetime import date
from unittest.mock import Mock, create_autospec
from uuid import uuid7

import pytest
from pydantic import SecretStr

from app.core.security import hash_password, verify_password
from app.exceptions import InvalidCredentials, UserAlreadyExists
from app.models.user import User, UserStatus
from app.repositories.user import UserRepository
from app.schemas.user import LoginRequest, UserCreate
from app.services import user as user_module
from app.services.email_verification_token import EmailVerificationTokenService
from app.services.user import UserService

data = UserCreate(
    username="test",
    email="test@mail.ru",
    password=SecretStr("qwerty123"),
    birth_date=date(2000, 1, 1),
)


@pytest.mark.anyio
async def test_create_rejects_existing_usernames() -> None:
    repository = create_autospec(UserRepository, instance=True)
    email_service = create_autospec(EmailVerificationTokenService, instance=True)
    repository.get_by_email.return_value = None
    repository.get_by_username.return_value = User(username=data.username)

    with pytest.raises(UserAlreadyExists):
        await UserService(repository, email_service).create_user(data)

    repository.get_by_username.assert_awaited_once_with(data.username)
    repository.add_user.assert_not_awaited()
    email_service.issue.assert_not_awaited()


@pytest.mark.anyio
async def test_create_rejects_existing_email() -> None:
    repository = create_autospec(UserRepository, instance=True)
    email_service = create_autospec(EmailVerificationTokenService, instance=True)
    repository.get_by_username.return_value = None
    repository.get_by_email.return_value = User(email=data.email)

    with pytest.raises(UserAlreadyExists):
        await UserService(repository, email_service).create_user(data)

    repository.get_by_email.assert_awaited_once_with(data.email)
    repository.add_user.assert_not_awaited()
    email_service.issue.assert_not_awaited()


@pytest.mark.anyio
async def test_create_user_issues_token_for_saved_user() -> None:
    repository = create_autospec(UserRepository, instance=True)
    email_service = create_autospec(EmailVerificationTokenService, instance=True)
    repository.get_by_email.return_value = None
    repository.get_by_username.return_value = None
    saved_user = User(id=uuid7(), email=data.email)
    repository.add_user.return_value = saved_user

    result = await UserService(repository, email_service).create_user(data)

    assert result is saved_user
    repository.add_user.assert_awaited_once()
    email_service.issue.assert_awaited_once_with(user_id=saved_user.id, address=saved_user.email)


LOGIN_PASSWORD = "test-login-password"


@pytest.fixture(scope="module")
def login_password_hash() -> str:
    return hash_password(LOGIN_PASSWORD)


@pytest.fixture
def login_service():
    repository = create_autospec(UserRepository, instance=True)
    email_service = create_autospec(EmailVerificationTokenService, instance=True)
    return UserService(repository, email_service), repository


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("field", "identifier", "other_field"),
    [("email", "anna@example.com", "username"), ("username", "Anna", "email")],
)
async def test_verify_user_accepts_active_account_by_selected_identifier(
    login_service, login_password_hash: str, field: str, identifier: str, other_field: str
) -> None:
    service, repository = login_service
    user = User(id=uuid7(), status=UserStatus.ACTIVE, password_hash=login_password_hash)
    lookup = getattr(repository, f"get_by_{field}")
    lookup.return_value = user
    request = LoginRequest.model_validate({field: identifier, "password": LOGIN_PASSWORD})

    assert await service.verify_user(request) is user

    lookup.assert_awaited_once_with(identifier)
    getattr(repository, f"get_by_{other_field}").assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status", "password"),
    [
        (UserStatus.ACTIVE, "wrong-login-password"),
        (UserStatus.PENDING, LOGIN_PASSWORD),
        (UserStatus.SUSPENDED, LOGIN_PASSWORD),
    ],
)
async def test_verify_user_rejects_wrong_password_or_inactive_status(
    login_service, login_password_hash: str, status: UserStatus, password: str
) -> None:
    service, repository = login_service
    repository.get_by_email.return_value = User(status=status, password_hash=login_password_hash)
    request = LoginRequest(email="anna@example.com", password=SecretStr(password))

    with pytest.raises(InvalidCredentials):
        await service.verify_user(request)


@pytest.mark.anyio
async def test_verify_user_reuses_valid_dummy_hash_for_unknown_accounts(
    login_service, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, repository = login_service
    repository.get_by_email.return_value = None
    repository.get_by_username.return_value = None
    rehash = Mock()
    verify = Mock(wraps=verify_password)
    monkeypatch.setattr(user_module, "hash_password", rehash)
    monkeypatch.setattr(user_module, "verify_password", verify)

    for request in (
        LoginRequest(email="missing@example.com", password=SecretStr(LOGIN_PASSWORD)),
        LoginRequest(username="Missing", password=SecretStr(LOGIN_PASSWORD)),
    ):
        with pytest.raises(InvalidCredentials):
            await service.verify_user(request)

    rehash.assert_not_called()
    assert verify.call_count == 2
    assert verify.call_args_list[0] == verify.call_args_list[1]
