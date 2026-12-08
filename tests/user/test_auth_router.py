from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_auth_session_service
from app.main import app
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
