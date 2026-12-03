from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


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
