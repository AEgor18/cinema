import asyncio
from io import BytesIO
from threading import get_ident

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.stub import Stubber

from app.adapters.s3_storage import S3ObjectStorage
from app.exceptions import StorageObjectNotFound


@pytest.fixture
def storage(monkeypatch):
    client = boto3.client(
        "s3", aws_access_key_id="test", aws_secret_access_key="test", region_name="us-east-1"
    )
    monkeypatch.setattr("app.adapters.s3_storage.boto3.client", lambda *args, **kwargs: client)
    adapter = S3ObjectStorage(
        endpoint_url="http://localhost:9000",
        bucket="posters",
        access_key="test",
        secret_key="test",
        max_size=4,
    )
    yield adapter, client
    adapter.close()


@pytest.mark.parametrize("content", [b"", b"abc", b"abcd"])
@pytest.mark.parametrize("content_type", [None, "image/png"])
def test_read_returns_content_and_closes_body(storage, content, content_type):
    adapter, client = storage
    body = BytesIO(content)
    response = {"Body": body, "ContentLength": len(content)}
    if content_type is not None:
        response["ContentType"] = content_type
    with Stubber(client) as stub:
        stub.add_response("get_object", response, {"Bucket": "posters", "Key": "film/poster"})
        result = asyncio.run(adapter.read("film/poster"))
        stub.assert_no_pending_responses()
    assert result.content == content
    assert result.content_type == (content_type or "application/octet-stream")
    assert body.closed


@pytest.mark.parametrize("reported_size", [3, 5])
def test_read_rejects_oversized_object_and_closes_body(storage, reported_size):
    adapter, client = storage
    body = BytesIO(b"abcde")
    with Stubber(client) as stub:
        stub.add_response(
            "get_object",
            {"Body": body, "ContentLength": reported_size},
            {"Bucket": "posters", "Key": "large"},
        )
        with pytest.raises(ValueError, match="Object is too large"):
            asyncio.run(adapter.read("large"))
    assert body.closed


def test_read_closes_body_on_read_failure(storage):
    class BrokenBody(BytesIO):
        def read(self, size=-1):
            raise OSError("connection lost")

    adapter, client = storage
    body = BrokenBody()
    with Stubber(client) as stub:
        stub.add_response("get_object", {"Body": body, "ContentLength": 1})
        with pytest.raises(OSError, match="connection lost"):
            asyncio.run(adapter.read("broken"))
    assert body.closed


def test_read_maps_missing_key(storage):
    adapter, client = storage
    with Stubber(client) as stub:
        stub.add_client_error("get_object", service_error_code="NoSuchKey", http_status_code=404)
        with pytest.raises(StorageObjectNotFound) as error:
            asyncio.run(adapter.read("missing"))
    assert error.value.args == ("missing",)
    assert isinstance(error.value.__cause__, ClientError)


@pytest.mark.parametrize(
    ("code", "http_status"),
    [("NoSuchBucket", 404), ("AccessDenied", 403), ("InternalError", 500)],
)
def test_read_preserves_other_s3_errors(storage, code, http_status):
    adapter, client = storage
    with Stubber(client) as stub:
        stub.add_client_error("get_object", service_error_code=code, http_status_code=http_status)
        with pytest.raises(ClientError) as error:
            asyncio.run(adapter.read("poster"))
    assert error.value.response["Error"]["Code"] == code


def test_read_runs_network_operation_in_worker_thread(storage, monkeypatch):
    adapter, client = storage
    threads = []

    def get_object(**kwargs):
        threads.append(get_ident())
        return {"Body": BytesIO(b"ok"), "ContentLength": 2}

    monkeypatch.setattr(client, "get_object", get_object)
    main_thread = get_ident()
    asyncio.run(adapter.read("poster"))
    assert len(threads) == 1
    assert threads[0] != main_thread


def test_close_releases_client(storage, monkeypatch):
    adapter, client = storage
    calls = []
    monkeypatch.setattr(client, "close", lambda: calls.append(True))
    adapter.close()
    assert calls == [True]
