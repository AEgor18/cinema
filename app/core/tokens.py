from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

import jwt


def create_token(user_id: UUID, key: str) -> str:
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=15)}

    return jwt.encode(payload, key, algorithm="HS256")


def verify_token(token: str, key: str) -> UUID:
    payload = jwt.decode(
        token,
        key,
        algorithms=["HS256"],
        options={"require": ["sub", "iat", "exp"]},
    )

    return UUID(payload["sub"])


def generate_token() -> str:
    return token_urlsafe(32)


def hash_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()
