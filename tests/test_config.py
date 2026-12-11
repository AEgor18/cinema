from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import (
    AuthSettings,
    EmailOutboxSettings,
    Settings,
    SmtpEmailSettings,
    StorageSettings,
    get_auth_settings,
    get_email_outbox_settings,
    get_smtp_settings,
    get_storage_settings,
)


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


@pytest.fixture
def smtp_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CINEMA_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("CINEMA_SMTP_PORT", "587")
    monkeypatch.setenv("CINEMA_SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("CINEMA_SMTP_PASSWORD", "test-app-password")
    monkeypatch.setenv("CINEMA_MAIL_BASE_URL", "http://localhost:3000")


@pytest.mark.usefixtures("smtp_environment")
def test_smtp_settings_read_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    settings = get_smtp_settings()

    assert settings.smtp_host == "smtp.example.com"
    assert settings.smtp_port == 587
    assert settings.smtp_username == "sender@example.com"
    assert settings.smtp_password.get_secret_value() == "test-app-password"
    assert "test-app-password" not in repr(settings)
    assert str(settings.mail_base_url) == "http://localhost:3000/"


@pytest.mark.usefixtures("smtp_environment")
def test_smtp_password_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CINEMA_SMTP_PASSWORD", raising=False)

    with pytest.raises(ValidationError) as exc_info:
        SmtpEmailSettings(_env_file=None)

    (error,) = exc_info.value.errors(include_input=False)
    assert error["loc"] == ("smtp_password",)
    assert error["type"] == "missing"


@pytest.mark.usefixtures("smtp_environment")
@pytest.mark.parametrize(
    ("variable", "value", "field"),
    [
        ("CINEMA_SMTP_PORT", "0", "smtp_port"),
        ("CINEMA_SMTP_PORT", "65536", "smtp_port"),
        ("CINEMA_SMTP_USERNAME", "invalid-email", "smtp_username"),
        ("CINEMA_SMTP_PASSWORD", "", "smtp_password"),
        ("CINEMA_MAIL_BASE_URL", "ftp://example.com", "mail_base_url"),
    ],
)
def test_smtp_settings_reject_invalid_values(
    monkeypatch: pytest.MonkeyPatch, variable: str, value: str, field: str
) -> None:
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValidationError) as exc_info:
        SmtpEmailSettings(_env_file=None)

    (error,) = exc_info.value.errors(include_input=False)
    assert error["loc"] == (field,)


def test_auth_settings_load_secret_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = "test-only-key-at-least-thirty-two-bytes-long"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CINEMA_JWT_SIGNING_KEY", key)

    settings = get_auth_settings()

    assert settings.jwt_signing_key.get_secret_value() == key
    assert key not in repr(settings)


def test_auth_settings_require_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CINEMA_JWT_SIGNING_KEY", raising=False)

    with pytest.raises(ValidationError) as error:
        AuthSettings(_env_file=None)

    assert error.value.errors(include_input=False)[0]["type"] == "missing"


@pytest.mark.parametrize("key", ["", "x" * 31])
def test_auth_settings_reject_short_key(key: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CINEMA_JWT_SIGNING_KEY", key)

    with pytest.raises(ValidationError) as error:
        AuthSettings(_env_file=None)

    issue = error.value.errors(include_input=False)[0]
    assert issue["loc"] == ("jwt_signing_key",)
    assert issue["type"] == "too_short"


@pytest.fixture
def storage_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CINEMA_S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("CINEMA_S3_BUCKET", "cinema-posters")
    monkeypatch.setenv("CINEMA_S3_ACCESS_KEY", "fake-storage-access")
    monkeypatch.setenv("CINEMA_S3_SECRET_KEY", "fake-storage-secret")


@pytest.mark.usefixtures("storage_environment")
def test_storage_settings_read_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    settings = get_storage_settings()

    assert str(settings.s3_endpoint_url) == "http://localhost:9000/"
    assert settings.s3_bucket == "cinema-posters"
    assert settings.s3_access_key.get_secret_value() == "fake-storage-access"
    assert settings.s3_secret_key.get_secret_value() == "fake-storage-secret"
    assert "fake-storage-access" not in repr(settings)
    assert "fake-storage-secret" not in repr(settings)


@pytest.mark.usefixtures("storage_environment")
@pytest.mark.parametrize(
    ("variable", "value", "field"),
    [
        ("CINEMA_S3_ENDPOINT_URL", "s3://cinema-posters", "s3_endpoint_url"),
        ("CINEMA_S3_BUCKET", "", "s3_bucket"),
        ("CINEMA_S3_ACCESS_KEY", "", "s3_access_key"),
        ("CINEMA_S3_SECRET_KEY", "", "s3_secret_key"),
        ("CINEMA_S3_SECRET_KEY", None, "s3_secret_key"),
    ],
)
def test_storage_settings_reject_incomplete_config(
    monkeypatch: pytest.MonkeyPatch, variable: str, value: str | None, field: str
) -> None:
    if value is None:
        monkeypatch.delenv(variable)
    else:
        monkeypatch.setenv(variable, value)

    with pytest.raises(ValidationError) as error:
        StorageSettings(_env_file=None)

    (issue,) = error.value.errors(include_input=False)
    assert issue["loc"] == (field,)
