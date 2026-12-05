from datetime import UTC, date, datetime
from types import SimpleNamespace
from uuid import uuid7

import pytest
from pydantic import ValidationError

from app.models.user import UserStatus
from app.schemas.user import UserCreate, UserRead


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
