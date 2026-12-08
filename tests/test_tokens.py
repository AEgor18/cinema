import re
from base64 import urlsafe_b64decode
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from app.core.tokens import create_token, generate_token, hash_token, verify_token

KEY = "test-only-key-at-least-thirty-two-bytes-long"
OTHER_KEY = "another-test-key-at-least-thirty-two-bytes-long"


def test_access_token_round_trip_and_lifetime() -> None:
    user_id = uuid4()

    token = create_token(user_id, KEY)
    claims = jwt.decode(token, KEY, algorithms=["HS256"])

    assert verify_token(token, KEY) == user_id
    assert claims["exp"] - claims["iat"] == 15 * 60


def test_verify_token_rejects_expired_token() -> None:
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "iat": now - timedelta(minutes=16),
            "exp": now - timedelta(minutes=1),
        },
        KEY,
        algorithm="HS256",
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        verify_token(token, KEY)


def test_verify_token_rejects_wrong_key() -> None:
    token = create_token(uuid4(), KEY)

    with pytest.raises(jwt.InvalidSignatureError):
        verify_token(token, OTHER_KEY)


def test_verify_token_rejects_altered_signature() -> None:
    content, signature = create_token(uuid4(), KEY).rsplit(".", maxsplit=1)
    new_first_char = "B" if signature.startswith("A") else "A"
    altered_token = f"{content}.{new_first_char}{signature[1:]}"

    with pytest.raises(jwt.InvalidSignatureError):
        verify_token(altered_token, KEY)


@pytest.mark.parametrize("missing_claim", ["sub", "iat", "exp"])
def test_verify_token_requires_each_claim(missing_claim: str) -> None:
    now = datetime.now(UTC)
    claims = {"sub": str(uuid4()), "iat": now, "exp": now + timedelta(minutes=15)}
    del claims[missing_claim]
    token = jwt.encode(claims, KEY, algorithm="HS256")

    with pytest.raises(jwt.MissingRequiredClaimError) as error:
        verify_token(token, KEY)

    assert error.value.claim == missing_claim


def test_verify_token_rejects_unexpected_algorithm() -> None:
    now = datetime.now(UTC)
    token = jwt.encode(
        {"sub": str(uuid4()), "iat": now, "exp": now + timedelta(minutes=15)},
        "z" * 48,
        algorithm="HS384",
    )

    with pytest.raises(jwt.InvalidAlgorithmError):
        verify_token(token, "z" * 48)


def test_generate_refresh_token_encodes_32_bytes_as_url_safe_text() -> None:
    token = generate_token()

    assert re.fullmatch(r"[A-Za-z0-9_-]+", token)
    assert len(urlsafe_b64decode(token + "=" * (-len(token) % 4))) == 32


def test_hash_refresh_token_returns_sha256_hex() -> None:
    assert hash_token("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
