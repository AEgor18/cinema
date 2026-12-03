from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

from app import main
from app.main import app


def test_fastapi_responds(monkeypatch: pytest.MonkeyPatch) -> None:
    url = "postgresql+asyncpg://test:test@127.0.0.1:1/cinema"
    monkeypatch.setenv("CINEMA_DATABASE_URL", url)
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200

    assert response.json() == {"status": "ok"}


def test_lifespan_creates_and_disposes_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "postgresql+asyncpg://test:test@127.0.0.1:1/cinema"
    engine = SimpleNamespace(dispose=AsyncMock())
    session_factory = object()

    make_engine = Mock(return_value=engine)
    make_session_factory = Mock(return_value=session_factory)

    monkeypatch.setenv("CINEMA_DATABASE_URL", url)
    monkeypatch.setattr(main, "make_engine", make_engine)
    monkeypatch.setattr(main, "make_session_factory", make_session_factory)

    with TestClient(main.app):
        make_engine.assert_called_once_with(url)
        make_session_factory.assert_called_once_with(engine)
        assert main.app.state.session_factory is session_factory
        engine.dispose.assert_not_awaited()

    engine.dispose.assert_awaited_once()
