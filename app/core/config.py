from cryptography.fernet import Fernet
from pydantic import EmailStr, Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CINEMA_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str


class EmailOutboxSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CINEMA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    outbox_encryption_key: SecretStr

    @field_validator("outbox_encryption_key")
    @classmethod
    def validate_outbox_encryption_key(cls, value: SecretStr) -> SecretStr:
        try:
            Fernet(value.get_secret_value())
        except ValueError as exc:
            raise ValueError("Outbox encryption key must be a valid Fernet key") from exc

        return value


class SmtpEmailSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CINEMA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    smtp_host: str
    smtp_port: int = Field(ge=1, le=65535)
    smtp_username: EmailStr
    smtp_password: SecretStr = Field(min_length=1)
    mail_base_url: HttpUrl


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CINEMA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    jwt_signing_key: SecretStr = Field(min_length=32)


class StorageSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CINEMA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    s3_endpoint_url: HttpUrl
    s3_bucket: str = Field(min_length=1)
    s3_access_key: SecretStr = Field(min_length=1)
    s3_secret_key: SecretStr = Field(min_length=1)


class RabbitMqSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CINEMA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    broker_url: str


def get_rabbitmq_settings() -> RabbitMqSettings:
    return RabbitMqSettings()  # type: ignore[call-arg]


def get_storage_settings() -> StorageSettings:
    return StorageSettings()  # type: ignore[call-arg]


def get_auth_settings() -> AuthSettings:
    return AuthSettings()  # type: ignore[call-arg]


def get_smtp_settings() -> SmtpEmailSettings:
    return SmtpEmailSettings()  # type: ignore[call-arg]


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


def get_email_outbox_settings() -> EmailOutboxSettings:
    return EmailOutboxSettings()  # type: ignore[call-arg]
