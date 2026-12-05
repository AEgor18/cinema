from datetime import date
from unittest.mock import create_autospec

import pytest
from pydantic import SecretStr

from app.exceptions import UserAlreadyExists
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate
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
    repository.get_by_email.return_value = None
    repository.get_by_username.return_value = User(username=data.username)

    with pytest.raises(UserAlreadyExists):
        await UserService(repository).create_user(data)

    repository.get_by_username.assert_awaited_once_with(data.username)
    repository.add_user.assert_not_awaited()


@pytest.mark.anyio
async def test_create_rejects_existing_email() -> None:
    repository = create_autospec(UserRepository, instance=True)
    repository.get_by_username.return_value = None
    repository.get_by_email.return_value = User(email=data.email)

    with pytest.raises(UserAlreadyExists):
        await UserService(repository).create_user(data)

    repository.get_by_email.assert_awaited_once_with(data.email)
    repository.add_user.assert_not_awaited()


@pytest.mark.anyio
async def test_create_user() -> None:
    repository = create_autospec(UserRepository, instance=True)
    repository.get_by_email.return_value = None
    repository.get_by_username.return_value = None
    await UserService(repository).create_user(data)
    repository.add_user.assert_awaited_once()
    repository.add_user.side_effect = lambda user: user
