from datetime import UTC, date, datetime
from types import SimpleNamespace
from uuid import uuid7

import pytest
from pydantic import ValidationError

from app.models.user import UserStatus
from app.schemas.user import LoginRequest, UserCreate, UserRead


def valid_payload() -> dict[str, str]:
    return {
        "username": "Anna",
        "email": "anna@example.com",
        "password": "QwertY123",
        "birth_date": "2000-01-01",
    }


def test_valid_request() -> None:
    request = UserCreate.model_validate(valid_payload())

    assert request.username == "Anna"
    assert request.email == "anna@example.com"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("email", "not-an-email"),
        ("password", "short"),
        ("birth_date", "2099-01-01"),
        ("role", "admin"),
    ],
)
def test_rejects_invalid_field(field: str, value: str) -> None:
    payload = {**valid_payload(), field: value}

    with pytest.raises(ValidationError) as error:
        UserCreate.model_validate(payload)

    assert error.value.errors()[0]["loc"] == (field,)


def test_read_schema_exposes_only_allowed_fields() -> None:
    record = SimpleNamespace(
        id=uuid7(),
        username="Anna",
        email="anna@example.com",
        status="pending",
        birth_date=date(2000, 1, 1),
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        password_hash="qwejbqjwbjsnjd",
    )

    response = UserRead.model_validate(record)

    assert response.model_dump() == {
        "id": record.id,
        "email": "anna@example.com",
        "username": "Anna",
        "birth_date": record.birth_date,
        "created_at": record.created_at,
        "status": UserStatus.PENDING,
    }


@pytest.mark.parametrize(
    ("identifier", "email", "username"),
    [
        ({"email": "anna@example.com"}, "anna@example.com", None),
        ({"username": "Anna"}, None, "Anna"),
        ({"email": None, "username": "Anna"}, None, "Anna"),
    ],
)
def test_login_accepts_one_identifier(
    identifier: dict[str, str | None], email: str | None, username: str | None
) -> None:
    request = LoginRequest.model_validate({**identifier, "password": " QwertY123 "})

    assert request.email == email
    assert request.username == username
    assert request.password.get_secret_value() == " QwertY123 "


@pytest.mark.parametrize(
    "identifier",
    [{}, {"email": None, "username": None}, {"email": "anna@example.com", "username": "Anna"}],
)
def test_login_rejects_payload_without_exactly_one_identifier(
    identifier: dict[str, str | None],
) -> None:
    with pytest.raises(ValidationError) as error:
        LoginRequest.model_validate({**identifier, "password": "QwertY123"})

    assert any(item["loc"] == () for item in error.value.errors())


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"email": "not-an-email", "password": "QwertY123"}, "email"),
        ({"username": "ab", "password": "QwertY123"}, "username"),
        ({"username": "a" * 36, "password": "QwertY123"}, "username"),
        ({"username": "Anna"}, "password"),
        ({"username": "Anna", "password": ""}, "password"),
        ({"username": "Anna", "password": "x" * 129}, "password"),
    ],
)
def test_login_rejects_invalid_fields(payload: dict[str, str], field: str) -> None:
    with pytest.raises(ValidationError) as error:
        LoginRequest.model_validate(payload)

    assert error.value.errors()[0]["loc"] == (field,)
