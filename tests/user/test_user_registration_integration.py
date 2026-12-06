import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from asyncpg import UniqueViolationError
from httpx2 import ASGITransport, AsyncClient
from pwdlib import PasswordHash
from sqlalchemy import delete, select, tuple_
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app.main import app
from app.models.email_verification_outbox import EmailVerificationOutbox
from app.models.email_verification_token import EmailVerificationToken
from app.models.user import User, UserRole, UserStatus
from app.repositories.user import UserRepository
from app.services.email_verification_token import EmailVerificationTokenService

pytestmark = pytest.mark.anyio

PASSWORD = "integration-test-password"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def registration_db(monkeypatch: pytest.MonkeyPatch):
    test_url = os.getenv("CINEMA_TEST_DATABASE_URL")
    if not test_url:
        pytest.skip("Set CINEMA_TEST_DATABASE_URL to run the PostgreSQL integration tests")

    url = make_url(test_url)
    if url.drivername != "postgresql+asyncpg" or not (url.database or "").endswith("_test"):
        pytest.fail("Use a dedicated postgresql+asyncpg database with a name ending in _test")

    monkeypatch.setenv("CINEMA_DATABASE_URL", test_url)
    submitted: set[tuple[str, str]] = set()

    async with app.router.lifespan_context(app):
        factory = app.state.session_factory
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client:

            async def register(payload: dict[str, str]):
                submitted.add((payload["username"], payload["email"].lower()))
                return await client.post("/users", json=payload)

            try:
                yield register, factory
            finally:
                if submitted:
                    async with factory.begin() as session:
                        await session.execute(
                            delete(User).where(tuple_(User.username, User.email).in_(submitted))
                        )


def registration_payload() -> dict[str, str]:
    username = f"test_{uuid4().hex[:16]}"
    return {
        "username": username,
        "email": f"{username}@example.com",
        "password": PASSWORD,
        "birth_date": "2000-01-01",
    }


@pytest.fixture
async def verification_outbox_job(registration_db):
    register, factory = registration_db
    response = await register(registration_payload())
    assert response.status_code == 201, response.text

    async with factory.begin() as session:
        # Seed a separate token so this fixture also works when registration starts queuing mail.
        token = EmailVerificationToken(
            user_id=UUID(response.json()["id"]),
            token_hash=uuid4().hex + uuid4().hex,
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )
        session.add(token)
        await session.flush()
        job = EmailVerificationOutbox(token_id=token.id, encrypted_payload=b"test-ciphertext")
        session.add(job)
        await session.flush()
        token_id, job_id = token.id, job.id

    return factory, token_id, job_id


async def test_outbox_rejects_second_job_for_same_token(verification_outbox_job) -> None:
    factory, token_id, _ = verification_outbox_job

    with pytest.raises(IntegrityError) as exc_info:
        async with factory.begin() as session:
            session.add(
                EmailVerificationOutbox(token_id=token_id, encrypted_payload=b"other-ciphertext")
            )
            await session.flush()

    assert isinstance(exc_info.value.driver_exception, UniqueViolationError)


async def test_outbox_job_is_deleted_with_token(verification_outbox_job) -> None:
    factory, token_id, job_id = verification_outbox_job

    async with factory.begin() as session:
        assert await session.get(EmailVerificationOutbox, job_id) is not None
        await session.execute(
            delete(EmailVerificationToken).where(EmailVerificationToken.id == token_id)
        )

    async with factory() as session:
        assert await session.get(EmailVerificationOutbox, job_id) is None


async def test_registration_commits_user_and_token_in_postgresql(registration_db) -> None:
    register, factory = registration_db
    payload = registration_payload()
    response = await register({**payload, "email": payload["email"].upper()})

    assert response.status_code == 201, response.text
    body = response.json()
    user_id = UUID(body["id"])
    assert user_id.version == 7
    assert body["email"] == payload["email"]
    assert body["status"] == "pending"
    assert "password" not in body
    assert "password_hash" not in body
    assert "token" not in body
    assert "token_hash" not in body

    async with factory() as session:
        saved_user = await session.get(User, user_id)
        assert saved_user is not None
        assert saved_user.username == payload["username"]
        assert saved_user.email == payload["email"]
        assert saved_user.status == UserStatus.PENDING
        assert saved_user.role == UserRole.USER
        assert saved_user.email_verified_at is None
        assert PasswordHash.recommended().verify(PASSWORD, saved_user.password_hash)
        token_query = select(EmailVerificationToken).where(
            EmailVerificationToken.user_id == user_id
        )
        saved_token = (await session.scalars(token_query)).one()
        assert saved_token.used_at is None


async def test_registration_rolls_back_user_and_token_if_issuance_fails(
    registration_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    register, factory = registration_db
    original_issue = EmailVerificationTokenService.issue
    issued_for: list[UUID] = []

    async def issue_then_fail(service: EmailVerificationTokenService, user_id: UUID) -> str:
        await original_issue(service, user_id)
        issued_for.append(user_id)
        raise RuntimeError("token issuance failed after flush")

    monkeypatch.setattr(EmailVerificationTokenService, "issue", issue_then_fail)

    response = await register(registration_payload())

    assert response.status_code == 500, response.text
    (user_id,) = issued_for
    async with factory() as session:
        assert await session.get(User, user_id) is None
        token_query = select(EmailVerificationToken).where(
            EmailVerificationToken.user_id == user_id
        )
        assert (await session.scalars(token_query)).first() is None


@pytest.mark.parametrize("field", ["email", "username"])
async def test_registration_rejects_committed_duplicate(registration_db, field) -> None:
    register, factory = registration_db
    first = registration_payload()
    second = registration_payload()
    second[field] = first[field].upper() if field == "email" else first[field]

    created = await register(first)
    assert created.status_code == 201, created.text
    duplicate = await register(second)
    assert duplicate.status_code == 409, duplicate.text

    user_id = UUID(created.json()["id"])
    async with factory() as session:
        token_query = select(EmailVerificationToken.id).where(
            EmailVerificationToken.user_id == user_id
        )
        assert (await session.scalars(token_query)).one()


@pytest.mark.parametrize("field", ["email", "username"])
async def test_concurrent_registration_returns_one_conflict(
    registration_db, monkeypatch: pytest.MonkeyPatch, field
) -> None:
    register, factory = registration_db
    first = registration_payload()
    second = registration_payload()
    second[field] = first[field].upper() if field == "email" else first[field]
    both_ready_to_insert = asyncio.Barrier(2)
    original_add = UserRepository.add_user

    async def synchronized_add(repository: UserRepository, user: User) -> User:
        # Wait until both requests passed the real SELECTs, then run both real INSERTs.
        await both_ready_to_insert.wait()
        return await original_add(repository, user)

    monkeypatch.setattr(UserRepository, "add_user", synchronized_add)

    async with asyncio.timeout(10):
        responses = await asyncio.gather(register(first), register(second))

    async with factory() as session:
        column = User.email if field == "email" else User.username
        saved_ids = list(await session.scalars(select(User.id).where(column == first[field])))
    assert len(saved_ids) == 1
    assert sorted(response.status_code for response in responses) == [201, 409]
    created = next(response for response in responses if response.status_code == 201)
    assert UUID(created.json()["id"]) == saved_ids[0]
