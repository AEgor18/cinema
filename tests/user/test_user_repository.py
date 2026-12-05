from unittest.mock import create_autospec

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
