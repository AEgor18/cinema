import asyncio
from contextlib import closing
from dataclasses import dataclass

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.exceptions import StorageObjectNotFound


@dataclass
class ObjectContent:
    content: bytes
    content_type: str


class S3ObjectStorage:
    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket: str,
        access_key: str,
        secret_key: str,
        max_size: int = 5 * 1024 * 1024,
    ) -> None:
        self._bucket = bucket
        self._max_size = max_size
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="us-east-1",
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                connect_timeout=3,
                read_timeout=5,
                retries={"mode": "standard", "total_max_attempts": 2},
            ),
        )

    async def read(self, object_key: str) -> ObjectContent:
        return await asyncio.to_thread(self._read, object_key)

    def _read(self, object_key: str) -> ObjectContent:
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=object_key)
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            if code == "NoSuchKey":
                raise StorageObjectNotFound(object_key) from exc

            raise

        with closing(response["Body"]) as body:
            if response["ContentLength"] > self._max_size:
                raise ValueError("Object is too large")

            content = body.read(self._max_size + 1)
            if len(content) > self._max_size:
                raise ValueError("Object is too large")

        return ObjectContent(
            content=content, content_type=response.get("ContentType") or "application/octet-stream"
        )

    def close(self) -> None:
        self._client.close()
