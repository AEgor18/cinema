from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import create_autospec
from uuid import uuid7

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tokens import create_token
from app.dependencies import get_session, get_user_service
from app.exceptions import UserAlreadyExists
from app.main import app
from app.models.user import User, UserStatus
from app.services.user import UserService

REGISTRATION_DATA = {
    "username": "anna",
    "email": "anna@example.com",
    "password": "test-password",
    "birth_date": "2000-01-01",
}
PROFILE_SIGNING_KEY = "test-profile-signing-key-at-least-thirty-two-bytes"


@pytest.fixture
def registration_api(monkeypatch: pytest.MonkeyPatch):
    saved_user = User(
        id=uuid7(),
        username="anna",
        email="anna@example.com",
        birth_date=date(2000, 1, 1),
        status=UserStatus.PENDING,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        password_hash="test-hash",
    )
    service = create_autospec(UserService, instance=True)
    service.create_user.return_value = saved_user

    monkeypatch.setenv(
        "CINEMA_DATABASE_URL",
        "postgresql+asyncpg://test:test@127.0.0.1:1/cinema",
    )
    monkeypatch.setitem(app.dependency_overrides, get_user_service, lambda: service)

    with TestClient(app) as client:
        yield client, service, saved_user


def test_user_register(registration_api) -> None:
    client, service, saved_user = registration_api
    response = client.post("/users", json=REGISTRATION_DATA)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == str(saved_user.id)
    assert body["email"] == "anna@example.com"
    assert body["status"] == "pending"
    assert "password" not in body
    assert "password_hash" not in body
    service.create_user.assert_awaited_once()


def test_register_same_user_twice_returns_conflict(registration_api) -> None:
    client, service, saved_user = registration_api
    service.create_user.side_effect = [saved_user, UserAlreadyExists()]

    first = client.post("/users", json=REGISTRATION_DATA)
    second = client.post("/users", json=REGISTRATION_DATA)

    assert first.status_code == 201
    assert second.status_code == 409
    assert service.create_user.await_count == 2


def test_register_rejects_invalid_email_before_calling_service(registration_api) -> None:
    client, service, _ = registration_api

    response = client.post("/users", json={**REGISTRATION_DATA, "email": "not-an-email"})

    assert response.status_code == 422
    assert any(error["loc"] == ["body", "email"] for error in response.json()["detail"])
    service.create_user.assert_not_awaited()


@pytest.fixture
def profile_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CINEMA_JWT_SIGNING_KEY", PROFILE_SIGNING_KEY)
    session = create_autospec(AsyncSession, instance=True)

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, override_session)
    return TestClient(app, raise_server_exceptions=False), session


def test_me_returns_profile_of_active_user(profile_api) -> None:
    client, session = profile_api
    user = User(
        id=uuid7(),
        username="anna",
        email="anna@example.com",
        birth_date=date(2000, 1, 1),
        status=UserStatus.ACTIVE,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        password_hash="test-hash",
    )
    session.scalar.return_value = user
    token = create_token(user.id, PROFILE_SIGNING_KEY)

    response = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(user.id)
    assert body["email"] == user.email
    assert body["status"] == "active"
    assert "password_hash" not in body
    assert session.scalar.await_args.args[0].whereclause.compare(User.id == user.id)


@pytest.mark.parametrize("state", [None, UserStatus.PENDING, UserStatus.SUSPENDED])
def test_me_rejects_missing_or_inactive_user(profile_api, state: UserStatus | None) -> None:
    client, session = profile_api
    user_id = uuid7()
    session.scalar.return_value = User(id=user_id, status=state) if state is not None else None
    token = create_token(user_id, PROFILE_SIGNING_KEY)

    response = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "Basic demo"}, {"Authorization": "Bearer demo"}]
)
def test_me_rejects_missing_or_malformed_bearer(profile_api, headers: dict[str, str]) -> None:
    client, session = profile_api

    response = client.get("/users/me", headers=headers)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    session.scalar.assert_not_awaited()


@pytest.mark.parametrize("reason", ["expired", "wrong-key", "invalid-sub"])
def test_me_rejects_unusable_signed_token(profile_api, reason: str) -> None:
    client, session = profile_api
    now = datetime.now(UTC)
    claims = {
        "sub": "not-a-uuid" if reason == "invalid-sub" else str(uuid7()),
        "iat": now - timedelta(minutes=15),
        "exp": now + timedelta(minutes=-1 if reason == "expired" else 1),
    }
    key = "y" * 32 if reason == "wrong-key" else PROFILE_SIGNING_KEY
    token = jwt.encode(claims, key, algorithm="HS256")

    response = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    session.scalar.assert_not_awaited()
