from datetime import UTC, date, datetime
from unittest.mock import create_autospec
from uuid import uuid7

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_user_service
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
