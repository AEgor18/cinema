from unittest.mock import create_autospec
from uuid import uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.user import UserRepository


@pytest.mark.anyio
async def test_add_flushes_without_committing() -> None:
    session = create_autospec(AsyncSession, instance=True)
    user = User()

    result = await UserRepository(session).add_user(user)

    assert result is user
    session.add.assert_called_once_with(user)
    session.flush.assert_awaited_once()
    session.commit.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize("exists", [True, False], ids=["found", "missing"])
async def test_get_user_by_id_returns_lookup_result(exists: bool) -> None:
    session = create_autospec(AsyncSession, instance=True)
    user_id = uuid7()
    user = User(id=user_id) if exists else None
    session.scalar.return_value = user

    result = await UserRepository(session).get_user_by_id(user_id)

    assert result is user
    session.scalar.assert_awaited_once()
    statement = session.scalar.await_args.args[0]
    assert statement.whereclause.compare(User.id == user_id)
