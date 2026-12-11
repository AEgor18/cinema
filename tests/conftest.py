from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.core.config import StorageSettings
from app.main import app


@pytest.fixture(autouse=True)
def isolate_lifespan_storage(monkeypatch):
    settings = StorageSettings(
        _env_file=None,
        s3_endpoint_url="http://localhost:9000",
        s3_bucket="test-posters",
        s3_access_key="test-access",
        s3_secret_key="test-secret",
    )
    monkeypatch.setattr("app.main.get_storage_settings", lambda: settings)
    monkeypatch.setattr("app.main.S3ObjectStorage", lambda **kwargs: SimpleNamespace(close=Mock()))


@pytest.fixture
def test_client():
    return TestClient(app)
