from datetime import UTC, datetime, timedelta
from unittest.mock import create_autospec
from uuid import uuid7

import pytest

from app.core.tokens import hash_token, verify_token
from app.exceptions import InvalidCredentials
from app.models.auth_session import AuthSession
from app.models.refresh_token import RefreshToken
from app.repositories.auth_session import AuthSessionRepository
from app.services.auth_session import AuthSessionService
from app.services.user import UserService

KEY = "test-signing-key-for-refresh-at-least-32-bytes"
OLD_TOKEN = "original-test-refresh-token"


@pytest.fixture
def rotation():
    repository = create_autospec(AuthSessionRepository, instance=True)
    user_service = create_autospec(UserService, instance=True)
    service = AuthSessionService(repository, user_service, KEY)
    auth_session = AuthSession(
        id=uuid7(), user_id=uuid7(), expires_at=datetime.now(UTC) + timedelta(days=1)
    )
    old_token = RefreshToken(session_id=auth_session.id, token_hash=hash_token(OLD_TOKEN))
    repository.get_session_id_by_token_hash.return_value = auth_session.id
    repository.get_session_for_update.return_value = auth_session
    repository.get_refresh_token.return_value = old_token
    return service, repository, auth_session, old_token


@pytest.mark.anyio
async def test_refresh_rotates_token_in_same_session_without_extending_expiry(rotation) -> None:
    service, repository, auth_session, old_token = rotation
    original_expiry = auth_session.expires_at

    tokens = await service.refresh(OLD_TOKEN)

    assert [call[0] for call in repository.mock_calls] == [
        "get_session_id_by_token_hash",
        "get_session_for_update",
        "get_refresh_token",
        "add_refresh_token",
    ]
    repository.get_session_id_by_token_hash.assert_awaited_once_with(old_token.token_hash)
    repository.get_session_for_update.assert_awaited_once_with(auth_session.id)
    repository.get_refresh_token.assert_awaited_once_with(old_token.token_hash)
    new_token = repository.add_refresh_token.await_args.args[0]
    assert new_token.session_id == auth_session.id
    assert new_token.token_hash == hash_token(tokens.refresh_token)
    assert tokens.refresh_token != OLD_TOKEN
    assert verify_token(tokens.access_token, KEY) == auth_session.user_id
    assert old_token.used_at is not None
    assert auth_session.expires_at == original_expiry


@pytest.mark.anyio
@pytest.mark.parametrize(
    "reason", ["unknown", "missing-session", "missing-token", "expired", "revoked"]
)
async def test_refresh_rejects_unusable_credentials_without_writes(rotation, reason: str) -> None:
    service, repository, auth_session, old_token = rotation
    now = datetime.now(UTC)
    match reason:
        case "unknown":
            repository.get_session_id_by_token_hash.return_value = None
        case "missing-session":
            repository.get_session_for_update.return_value = None
        case "missing-token":
            repository.get_refresh_token.return_value = None
        case "expired":
            auth_session.expires_at = now
        case "revoked":
            auth_session.revoked_at = now
    previous_use = old_token.used_at

    with pytest.raises(InvalidCredentials):
        await service.refresh(OLD_TOKEN)

    assert old_token.used_at == previous_use
    repository.add_refresh_token.assert_not_awaited()


@pytest.mark.anyio
async def test_refresh_replay_revokes_active_session_without_issuing_tokens(rotation) -> None:
    service, repository, auth_session, old_token = rotation
    used_at = datetime.now(UTC) - timedelta(minutes=1)
    old_token.used_at = used_at
    original_expiry = auth_session.expires_at

    assert await service.refresh(OLD_TOKEN) is None

    assert auth_session.revoked_at is not None
    assert auth_session.revoked_at > used_at
    assert auth_session.expires_at == original_expiry
    assert old_token.used_at == used_at
    repository.add_refresh_token.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize("session_state", ["expired", "revoked"])
async def test_refresh_replay_preserves_inactive_session(rotation, session_state: str) -> None:
    service, repository, auth_session, old_token = rotation
    now = datetime.now(UTC)
    old_token.used_at = now - timedelta(minutes=2)
    if session_state == "expired":
        auth_session.expires_at = now
    else:
        auth_session.revoked_at = now - timedelta(minutes=1)
    previous_revocation = auth_session.revoked_at

    with pytest.raises(InvalidCredentials):
        await service.refresh(OLD_TOKEN)

    assert auth_session.revoked_at == previous_revocation
    repository.add_refresh_token.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize("rotated", [False, True], ids=["current-token", "rotated-token"])
async def test_logout_revokes_session_only_once(rotation, rotated: bool) -> None:
    service, repository, auth_session, old_token = rotation
    if rotated:
        old_token.used_at = datetime.now(UTC)

    assert await service.logout(OLD_TOKEN) is None
    first_revocation = auth_session.revoked_at
    assert first_revocation is not None
    repository.get_session_id_by_token_hash.assert_awaited_once_with(old_token.token_hash)
    repository.get_session_for_update.assert_awaited_once_with(auth_session.id)

    assert await service.logout(OLD_TOKEN) is None
    assert auth_session.revoked_at == first_revocation
    repository.add_refresh_token.assert_not_awaited()


@pytest.mark.anyio
async def test_logout_unknown_token_returns_without_locking(rotation) -> None:
    service, repository, auth_session, _ = rotation
    repository.get_session_id_by_token_hash.return_value = None

    assert await service.logout("unknown-test-refresh-token") is None

    assert auth_session.revoked_at is None
    repository.get_session_for_update.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize("reason", ["missing-session", "expired"])
async def test_logout_leaves_missing_or_expired_session_unchanged(rotation, reason: str) -> None:
    service, repository, auth_session, _ = rotation
    if reason == "expired":
        auth_session.expires_at = datetime.now(UTC)
    else:
        repository.get_session_for_update.return_value = None

    assert await service.logout(OLD_TOKEN) is None

    assert auth_session.revoked_at is None
