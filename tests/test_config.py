from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import EmailOutboxSettings, Settings, get_email_outbox_settings


def test_reads_database_url_from_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CINEMA_DATABASE_URL", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("CINEMA_DATABASE_URL=https://from-file.example\n", encoding="utf-8")

    settings = Settings(_env_file=env_file)

    assert settings.database_url == "https://from-file.example"


def test_environment_overrides_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("CINEMA_DATABASE_URL=https://from-file.example\n", encoding="utf-8")
    monkeypatch.setenv("CINEMA_DATABASE_URL", "https://from-env.example")

    settings = Settings(_env_file=env_file)

    assert settings.database_url == "https://from-env.example"


def test_database_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CINEMA_DATABASE_URL", raising=False)

    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)


def test_outbox_settings_read_valid_key_from_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CINEMA_OUTBOX_ENCRYPTION_KEY", key)
    monkeypatch.delenv("CINEMA_DATABASE_URL", raising=False)

    settings = get_email_outbox_settings()

    assert settings.outbox_encryption_key.get_secret_value() == key


def test_outbox_key_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CINEMA_OUTBOX_ENCRYPTION_KEY", raising=False)

    with pytest.raises(ValidationError) as exc_info:
        EmailOutboxSettings(_env_file=None)

    (error,) = exc_info.value.errors()
    assert error["loc"] == ("outbox_encryption_key",)
    assert error["type"] == "missing"


def test_outbox_settings_reject_invalid_fernet_key(monkeypatch: pytest.MonkeyPatch) -> None:
    invalid_key = "not-a-fernet-key"
    monkeypatch.setenv("CINEMA_OUTBOX_ENCRYPTION_KEY", invalid_key)

    with pytest.raises(ValidationError, match="must be a valid Fernet key") as exc_info:
        EmailOutboxSettings(_env_file=None)

    (error,) = exc_info.value.errors(include_input=False)
    assert error["loc"] == ("outbox_encryption_key",)
    assert invalid_key not in str(exc_info.value)
