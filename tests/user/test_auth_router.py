from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_auth_session_service
from app.exceptions import InvalidCredentials
from app.main import app
from app.schemas.token import GrantTokens
from app.services.auth_session import AuthSessionService


@pytest.mark.parametrize(
    ("identifier", "password", "location"),
    [
        ({}, "test-secret-password", ["body"]),
        ({"email": "anna@example.com", "username": "Anna"}, "test-secret-password", ["body"]),
        ({"email": "invalid-email"}, "test-secret-password", ["body", "email"]),
        ({"username": "Anna"}, "p4ss!", ["body", "password"]),
    ],
    ids=["missing-identifier", "both-identifiers", "invalid-email", "short-password"],
)
def test_login_validation_returns_only_public_error_fields(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    identifier: dict[str, str],
    password: str,
    location: list[str],
) -> None:
    service = create_autospec(AuthSessionService, instance=True)
    monkeypatch.setitem(app.dependency_overrides, get_auth_session_service, lambda: service)

    response = test_client.post("/auth/login", json={**identifier, "password": password})

    assert response.status_code == 422
    assert password not in response.text
    (error,) = response.json()["detail"]
    assert set(error) == {"loc", "msg", "type"}
    assert error["loc"] == location
    service.login.assert_not_awaited()


def test_login_returns_tokens_with_200(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = create_autospec(AuthSessionService, instance=True)
    tokens = GrantTokens(access_token="test-access", refresh_token="test-refresh")
    service.login.return_value = tokens
    monkeypatch.setitem(app.dependency_overrides, get_auth_session_service, lambda: service)

    payload = {"username": "Anna", "password": "test-password"}
    response = test_client.post("/auth/login", json=payload)

    assert response.status_code == 200
    assert response.json() == tokens.model_dump()


def test_refresh_accepts_token_from_json(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = create_autospec(AuthSessionService, instance=True)
    tokens = GrantTokens(access_token="new-access", refresh_token="new-refresh")
    service.refresh.return_value = tokens
    monkeypatch.setitem(app.dependency_overrides, get_auth_session_service, lambda: service)

    response = test_client.post("/auth/refresh", json={"refresh_token": "old-refresh"})

    assert response.status_code == 200
    assert response.json() == tokens.model_dump()
    service.refresh.assert_awaited_once_with("old-refresh")


@pytest.mark.parametrize("replayed", [False, True], ids=["invalid", "replayed"])
def test_refresh_denials_have_same_public_response(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch, replayed: bool
) -> None:
    service = create_autospec(AuthSessionService, instance=True)
    if replayed:
        service.refresh.return_value = None
    else:
        service.refresh.side_effect = InvalidCredentials()
    monkeypatch.setitem(app.dependency_overrides, get_auth_session_service, lambda: service)

    response = test_client.post("/auth/refresh", json={"refresh_token": "old-refresh"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials"}


def test_logout_passes_json_token_and_returns_empty_204(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = create_autospec(AuthSessionService, instance=True)
    monkeypatch.setitem(app.dependency_overrides, get_auth_session_service, lambda: service)

    response = test_client.post("/auth/logout", json={"refresh_token": "test-refresh"})

    assert response.status_code == 204
    assert response.content == b""
    service.logout.assert_awaited_once_with("test-refresh")
