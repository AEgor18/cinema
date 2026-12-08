import pytest

from app.core.security import hash_password, verify_password

PASSWORD = " déjà vu 123 "


@pytest.fixture(scope="module")
def stored_password_hash() -> str:
    return hash_password(PASSWORD)


@pytest.mark.parametrize(
    ("candidate", "expected"),
    [(PASSWORD, True), ("different-password", False), (PASSWORD.strip(), False)],
)
def test_verify_password_matches_only_original_password(
    stored_password_hash: str, candidate: str, expected: bool
) -> None:
    assert verify_password(candidate, stored_password_hash) is expected
