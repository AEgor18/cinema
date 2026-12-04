from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CINEMA_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
