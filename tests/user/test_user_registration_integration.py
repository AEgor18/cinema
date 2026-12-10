import asyncio
import os
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from unittest.mock import create_autospec
from uuid import UUID, uuid4, uuid7

import pytest
from asyncpg import UniqueViolationError
from cryptography.fernet import Fernet
from httpx2 import ASGITransport, AsyncClient
from pwdlib import PasswordHash
from sqlalchemy import delete, func, select, tuple_, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.email_payload import EmailPayloadCipher
from app.core.tokens import verify_token
from app.exceptions import ConfirmReject, InvalidCredentials, TemporaryEmailDeliveryError
from app.main import app
from app.models.auth_session import AuthSession
from app.models.email_verification_outbox import EmailVerificationOutbox
from app.models.email_verification_token import EmailVerificationToken
from app.models.refresh_token import RefreshToken
from app.models.user import User, UserRole, UserStatus
from app.repositories.auth_session import AuthSessionRepository
from app.repositories.email_verification_outbox import EmailVerificationOutboxRepository
from app.repositories.email_verification_token import EmailVerificationTokenRepository
from app.repositories.user import UserRepository
from app.schemas.user import LoginRequest
from app.services import auth_session as auth_session_module
from app.services.auth_session import AuthSessionService
from app.services.email_confirmation import EmailConfirmationService
from app.services.email_verification_delivery import (
    EmailVerificationDeliveryService,
    VerificationEmailSender,
)
from app.services.email_verification_token import EmailVerificationTokenService
from app.services.user import UserService

pytestmark = pytest.mark.anyio

PASSWORD = "integration-test-password"
SIGNING_KEY = "integration-test-key-at-least-thirty-two-bytes"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def outbox_key(monkeypatch: pytest.MonkeyPatch) -> str:
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("CINEMA_OUTBOX_ENCRYPTION_KEY", key)
    return key


@pytest.fixture
async def registration_db(monkeypatch: pytest.MonkeyPatch, outbox_key):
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
async def pending_user(registration_db):
    register, factory = registration_db
    response = await register(registration_payload())
    assert response.status_code == 201, response.text
    return factory, UUID(response.json()["id"])


@pytest.fixture
async def stored_refresh_token(pending_user):
    factory, user_id = pending_user
    token_hash = sha256(uuid4().bytes).hexdigest()
    expires_at = datetime.now(UTC) + timedelta(days=30)

    async with factory.begin() as session:
        repository = AuthSessionRepository(session)
        auth_session = await repository.add_session(
            AuthSession(user_id=user_id, expires_at=expires_at)
        )
        token = await repository.add_refresh_token(
            RefreshToken(session_id=auth_session.id, token_hash=token_hash)
        )
        session_id, token_id = auth_session.id, token.id

    return factory, user_id, session_id, token_id, token_hash


async def test_new_refresh_token_and_session_are_unused(stored_refresh_token) -> None:
    factory, _, session_id, token_id, _ = stored_refresh_token
    async with factory() as session:
        auth_session = await session.get(AuthSession, session_id)
        token = await session.get(RefreshToken, token_id)
        assert auth_session is not None and token is not None
        assert auth_session.revoked_at is None
        assert token.used_at is None


async def test_auth_session_lock_serializes_refresh_requests(stored_refresh_token) -> None:
    factory, _, session_id, token_id, token_hash = stored_refresh_token
    used_at = datetime.now(UTC)
    second_pid: asyncio.Future[int] = asyncio.get_running_loop().create_future()

    async def read_after_lock() -> datetime | None:
        async with factory.begin() as session:
            repository = AuthSessionRepository(session)
            assert await repository.get_session_id_by_token_hash(token_hash) == session_id
            second_pid.set_result(await session.scalar(select(func.pg_backend_pid())))
            assert await repository.get_session_for_update(session_id) is not None
            token = await repository.get_refresh_token(token_hash)
            assert token is not None
            assert token.id == token_id
            return token.used_at

    async with asyncio.timeout(5), asyncio.TaskGroup() as tasks:
        async with factory.begin() as session:
            repository = AuthSessionRepository(session)
            assert await repository.get_session_for_update(session_id) is not None
            token = await session.get(RefreshToken, token_id)
            assert token is not None
            token.used_at = used_at
            await session.flush()

            read_task = tasks.create_task(read_after_lock())
            pid = await second_pid
            blockers = select(func.pg_blocking_pids(pid))
            # PostgreSQL doesn't signal lock waits via an asyncio event.
            while not await session.scalar(blockers):  # noqa: ASYNC110
                await asyncio.sleep(0.01)

    assert read_task.result() == used_at


async def test_refresh_lookup_distinguishes_token_generations(stored_refresh_token) -> None:
    factory, _, session_id, old_token_id, old_hash = stored_refresh_token
    used_at = datetime.now(UTC)
    new_hash = sha256(uuid4().bytes).hexdigest()
    unknown_hash = sha256(b"unknown-refresh-token").hexdigest()

    async with factory.begin() as session:
        old_token = await session.get(RefreshToken, old_token_id)
        assert old_token is not None
        old_token.used_at = used_at
        new_token = RefreshToken(session_id=session_id, token_hash=new_hash)
        session.add(new_token)
        await session.flush()
        new_token_id = new_token.id

    async with factory.begin() as session:
        repository = AuthSessionRepository(session)
        assert await repository.get_session_for_update(session_id) is not None
        old_token = await repository.get_refresh_token(old_hash)
        new_token = await repository.get_refresh_token(new_hash)
        assert old_token is not None and old_token.id == old_token_id
        assert old_token.used_at == used_at
        assert new_token is not None and new_token.id == new_token_id
        assert new_token.used_at is None
        assert await repository.get_refresh_token(unknown_hash) is None


async def test_duplicate_refresh_token_hash_rolls_back_new_session(stored_refresh_token) -> None:
    factory, user_id, _, _, token_hash = stored_refresh_token
    another_session_id = uuid7()

    with pytest.raises(IntegrityError) as error:
        async with factory.begin() as session:
            repository = AuthSessionRepository(session)
            await repository.add_session(
                AuthSession(
                    id=another_session_id,
                    user_id=user_id,
                    expires_at=datetime.now(UTC) + timedelta(days=30),
                )
            )
            await repository.add_refresh_token(
                RefreshToken(session_id=another_session_id, token_hash=token_hash)
            )

    assert isinstance(error.value.driver_exception, UniqueViolationError)
    async with factory() as session:
        assert await session.get(AuthSession, another_session_id) is None


@pytest.mark.parametrize("delete_owner", [False, True], ids=["session", "user"])
async def test_refresh_token_is_deleted_with_its_session_or_owner(
    stored_refresh_token, delete_owner: bool
) -> None:
    factory, user_id, session_id, token_id, _ = stored_refresh_token
    async with factory.begin() as session:
        stmt = (
            delete(User).where(User.id == user_id)
            if delete_owner
            else delete(AuthSession).where(AuthSession.id == session_id)
        )
        await session.execute(stmt)

    async with factory() as session:
        assert await session.get(AuthSession, session_id) is None
        assert await session.get(RefreshToken, token_id) is None


def make_auth_session_service(session: AsyncSession) -> AuthSessionService:
    user_service = UserService(
        UserRepository(session), create_autospec(EmailVerificationTokenService, instance=True)
    )
    return AuthSessionService(AuthSessionRepository(session), user_service, SIGNING_KEY)


async def test_issue_refresh_session_stores_only_hash_and_30_day_expiry(pending_user) -> None:
    factory, user_id = pending_user
    before = datetime.now(UTC)
    async with factory.begin() as session:
        raw_token = await make_auth_session_service(session).issue(user_id)
    after = datetime.now(UTC)

    async with factory() as session:
        auth_session = (
            await session.scalars(select(AuthSession).where(AuthSession.user_id == user_id))
        ).one()
        token_query = select(RefreshToken).where(RefreshToken.session_id == auth_session.id)
        token = (await session.scalars(token_query)).one()

    assert before + timedelta(days=30) <= auth_session.expires_at <= after + timedelta(days=30)
    assert auth_session.revoked_at is None
    assert token.used_at is None
    assert token.token_hash == sha256(raw_token.encode("utf-8")).hexdigest()
    assert token.token_hash != raw_token


async def test_issue_refresh_session_rolls_back_if_token_hash_conflicts(
    pending_user, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory, user_id = pending_user
    monkeypatch.setattr(auth_session_module, "generate_token", lambda: "duplicate-test-token")
    async with factory.begin() as session:
        await make_auth_session_service(session).issue(user_id)

    with pytest.raises(IntegrityError) as error:
        async with factory.begin() as session:
            await make_auth_session_service(session).issue(user_id)

    assert isinstance(error.value.driver_exception, UniqueViolationError)
    async with factory() as session:
        auth_session = (
            await session.scalars(select(AuthSession).where(AuthSession.user_id == user_id))
        ).one()
        token_query = select(RefreshToken).where(RefreshToken.session_id == auth_session.id)
        token = (await session.scalars(token_query)).one()
        assert token.used_at is None


async def test_rotation_rolls_back_old_token_usage_if_replacement_conflicts(
    pending_user, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory, user_id = pending_user
    async with factory.begin() as session:
        assert await UserRepository(session).activate_user(user_id=user_id, now=datetime.now(UTC))
        raw_token = await make_auth_session_service(session).issue(user_id)

    monkeypatch.setattr(auth_session_module, "generate_token", lambda: raw_token)
    with pytest.raises(IntegrityError) as error:
        async with factory.begin() as session:
            await make_auth_session_service(session).refresh(raw_token)

    assert isinstance(error.value.driver_exception, UniqueViolationError)
    async with factory() as session:
        token = await AuthSessionRepository(session).get_refresh_token(
            sha256(raw_token.encode("utf-8")).hexdigest()
        )
        assert token is not None
        assert token.used_at is None


async def test_refresh_replay_persists_revocation_and_rejects_replacement(pending_user) -> None:
    factory, user_id = pending_user
    async with factory.begin() as session:
        assert await UserRepository(session).activate_user(user_id=user_id, now=datetime.now(UTC))
        original_token = await make_auth_session_service(session).issue(user_id)

    async with factory.begin() as session:
        replacement = await make_auth_session_service(session).refresh(original_token)
        assert replacement is not None

    async with factory.begin() as session:
        assert await make_auth_session_service(session).refresh(original_token) is None

    async with factory() as session:
        original_hash = sha256(original_token.encode("utf-8")).hexdigest()
        original_record = await AuthSessionRepository(session).get_refresh_token(original_hash)
        assert original_record is not None
        auth_session = await session.get(AuthSession, original_record.session_id)
        assert auth_session is not None
        assert auth_session.revoked_at is not None

    with pytest.raises(InvalidCredentials):
        async with factory.begin() as session:
            await make_auth_session_service(session).refresh(replacement.refresh_token)


async def test_login_returns_access_jwt_and_matching_refresh_token(pending_user) -> None:
    factory, user_id = pending_user
    async with factory.begin() as session:
        assert await UserRepository(session).activate_user(user_id=user_id, now=datetime.now(UTC))
        user = await session.get(User, user_id)
        assert user is not None
        request = LoginRequest(username=user.username, password=PASSWORD)
        tokens = await make_auth_session_service(session).login(request)

    assert verify_token(tokens.access_token, SIGNING_KEY) == user_id

    async with factory() as session:
        token_query = (
            select(RefreshToken)
            .join(AuthSession, AuthSession.id == RefreshToken.session_id)
            .where(AuthSession.user_id == user_id)
        )
        token = (await session.scalars(token_query)).one()
        assert token.token_hash == sha256(tokens.refresh_token.encode("utf-8")).hexdigest()


@pytest.mark.parametrize("activate", [False, True], ids=["pending", "wrong-password"])
async def test_login_rejection_does_not_create_session(pending_user, activate: bool) -> None:
    factory, user_id = pending_user
    async with factory.begin() as session:
        if activate:
            assert await UserRepository(session).activate_user(
                user_id=user_id, now=datetime.now(UTC)
            )
        user = await session.get(User, user_id)
        assert user is not None
        password = "incorrect-test-password" if activate else PASSWORD
        request = LoginRequest(email=user.email, password=password)

    with pytest.raises(InvalidCredentials):
        async with factory.begin() as session:
            await make_auth_session_service(session).login(request)

    async with factory() as session:
        session_query = select(AuthSession.id).where(AuthSession.user_id == user_id)
        assert await session.scalar(session_query) is None


@pytest.fixture
async def login_api(pending_user, monkeypatch: pytest.MonkeyPatch):
    factory, user_id = pending_user
    monkeypatch.setenv("CINEMA_JWT_SIGNING_KEY", SIGNING_KEY)

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        yield client, factory, user_id


@pytest.mark.parametrize("identifier", ["email", "username"])
async def test_login_http_returns_verified_token_pair(login_api, identifier: str) -> None:
    client, factory, user_id = login_api
    async with factory.begin() as session:
        assert await UserRepository(session).activate_user(user_id=user_id, now=datetime.now(UTC))
        user = await session.get(User, user_id)
        assert user is not None
        payload = {identifier: getattr(user, identifier), "password": PASSWORD}

    response = await client.post("/auth/login", json=payload)

    assert response.status_code == 200, response.text
    tokens = response.json()
    assert set(tokens) == {"access_token", "refresh_token"}
    assert verify_token(tokens["access_token"], SIGNING_KEY) == user_id

    async with factory() as session:
        statement = (
            select(RefreshToken.token_hash)
            .join(AuthSession, AuthSession.id == RefreshToken.session_id)
            .where(AuthSession.user_id == user_id)
        )
        stored_hash = await session.scalar(statement)
    assert stored_hash == sha256(tokens["refresh_token"].encode("utf-8")).hexdigest()


async def test_refresh_http_commits_session_revocation_before_returning_401(login_api) -> None:
    client, factory, user_id = login_api
    async with factory.begin() as session:
        assert await UserRepository(session).activate_user(user_id=user_id, now=datetime.now(UTC))
        raw_token = await make_auth_session_service(session).issue(user_id)

    payload = {"refresh_token": raw_token}
    rotated = await client.post("/auth/refresh", json=payload)
    assert rotated.status_code == 200, rotated.text
    new_token = rotated.json()["refresh_token"]

    replayed = await client.post("/auth/refresh", json=payload)
    assert replayed.status_code == 401, replayed.text

    async with factory() as session:
        query = select(AuthSession).where(AuthSession.user_id == user_id)
        auth_session = (await session.scalars(query)).one()
        assert auth_session.revoked_at is not None

    denied = await client.post("/auth/refresh", json={"refresh_token": new_token})
    assert denied.status_code == 401, denied.text


async def test_logout_http_revokes_only_the_selected_session(login_api) -> None:
    client, factory, user_id = login_api
    async with factory.begin() as session:
        assert await UserRepository(session).activate_user(user_id=user_id, now=datetime.now(UTC))
        service = make_auth_session_service(session)
        first_token = await service.issue(user_id)
        second_token = await service.issue(user_id)

    first_payload = {"refresh_token": first_token}
    for payload in (first_payload, first_payload, {"refresh_token": "unknown-refresh-token"}):
        response = await client.post("/auth/logout", json=payload)
        assert response.status_code == 204, response.text
        assert response.content == b""

    revoked = await client.post("/auth/refresh", json=first_payload)
    assert revoked.status_code == 401, revoked.text

    unaffected = await client.post("/auth/refresh", json={"refresh_token": second_token})
    assert unaffected.status_code == 200, unaffected.text


@pytest.mark.parametrize("failure", ["unknown-email", "wrong-password", "pending", "suspended"])
async def test_login_http_rejects_credentials_without_creating_session(
    login_api, failure: str
) -> None:
    client, factory, user_id = login_api
    async with factory.begin() as session:
        user = await session.get(User, user_id)
        assert user is not None
        if failure == "wrong-password":
            user.status = UserStatus.ACTIVE
            user.email_verified_at = datetime.now(UTC)
        if failure == "suspended":
            user.status = UserStatus.SUSPENDED
        email = f"{uuid4().hex}@example.com" if failure == "unknown-email" else user.email
    password = "wrong-test-password" if failure == "wrong-password" else PASSWORD

    response = await client.post("/auth/login", json={"email": email, "password": password})

    assert response.status_code == 401, response.text
    assert response.json() == {"detail": "Invalid credentials"}
    async with factory() as session:
        statement = select(AuthSession.id).where(AuthSession.user_id == user_id)
        assert await session.scalar(statement) is None


async def test_activate_user_sets_active_status_and_verification_time(pending_user) -> None:
    factory, user_id = pending_user
    now = datetime(2030, 1, 1, tzinfo=UTC)

    async with factory.begin() as session:
        assert await UserRepository(session).activate_user(user_id=user_id, now=now) is True

    async with factory() as session:
        user = await session.get(User, user_id)
        assert user is not None
        assert user.status is UserStatus.ACTIVE
        assert user.email_verified_at == now


@pytest.mark.parametrize("status", [UserStatus.ACTIVE, UserStatus.SUSPENDED])
async def test_activate_user_preserves_non_pending_user(pending_user, status: UserStatus) -> None:
    factory, user_id = pending_user
    now = datetime(2030, 1, 1, tzinfo=UTC)
    verified_at = now - timedelta(days=1) if status is UserStatus.ACTIVE else None

    async with factory.begin() as session:
        user = await session.get(User, user_id)
        assert user is not None
        user.status = status
        user.email_verified_at = verified_at

    async with factory.begin() as session:
        assert await UserRepository(session).activate_user(user_id=user_id, now=now) is False

    async with factory() as session:
        user = await session.get(User, user_id)
        assert user is not None
        assert user.status is status
        assert user.email_verified_at == verified_at


async def test_activate_user_ignores_unknown_id(pending_user) -> None:
    factory, user_id = pending_user
    now = datetime(2030, 1, 1, tzinfo=UTC)

    async with factory.begin() as session:
        assert await UserRepository(session).activate_user(user_id=uuid7(), now=now) is False
        user = await session.get(User, user_id)
        assert user is not None
        assert user.status is UserStatus.PENDING
        assert user.email_verified_at is None


@pytest.fixture
async def email_confirmation_attempt(pending_user):
    factory, user_id = pending_user
    raw_token = uuid4().hex
    async with factory.begin() as session:
        token = await EmailVerificationTokenRepository(session).add_email_token(
            EmailVerificationToken(
                user_id=user_id,
                token_hash=sha256(raw_token.encode("utf-8")).hexdigest(),
                expires_at=datetime.now(UTC) + timedelta(minutes=30),
            )
        )
        token_id = token.id

    async def confirm(raw_token: str) -> None:
        async with factory.begin() as session:
            await EmailConfirmationService(
                UserRepository(session), EmailVerificationTokenRepository(session)
            ).confirm(raw_token)

    return factory, user_id, token_id, raw_token, confirm


async def test_confirm_activates_user_and_consumes_token(email_confirmation_attempt) -> None:
    factory, user_id, token_id, raw_token, confirm = email_confirmation_attempt

    await confirm(raw_token)
    with pytest.raises(ConfirmReject):
        await confirm(raw_token)

    async with factory() as session:
        user = await session.get(User, user_id)
        token = await session.get(EmailVerificationToken, token_id)
        assert user is not None and token is not None
        assert user.status is UserStatus.ACTIVE
        assert user.email_verified_at is not None
        assert user.email_verified_at == token.used_at


async def test_confirm_unknown_token_keeps_user_pending(email_confirmation_attempt) -> None:
    factory, user_id, token_id, _, confirm = email_confirmation_attempt

    with pytest.raises(ConfirmReject):
        await confirm(uuid4().hex)

    async with factory() as session:
        user = await session.get(User, user_id)
        token = await session.get(EmailVerificationToken, token_id)
        assert user is not None and token is not None
        assert user.status is UserStatus.PENDING
        assert user.email_verified_at is None
        assert token.used_at is None


async def test_confirm_rolls_back_token_when_user_is_suspended(email_confirmation_attempt) -> None:
    factory, user_id, token_id, raw_token, confirm = email_confirmation_attempt
    async with factory.begin() as session:
        await session.execute(
            update(User).where(User.id == user_id).values(status=UserStatus.SUSPENDED)
        )

    with pytest.raises(ConfirmReject):
        await confirm(raw_token)

    async with factory() as session:
        user = await session.get(User, user_id)
        token = await session.get(EmailVerificationToken, token_id)
        assert user is not None and token is not None
        assert user.status is UserStatus.SUSPENDED
        assert user.email_verified_at is None
        assert token.used_at is None


@pytest.fixture
async def email_confirmation_api(registration_db, outbox_key):
    register, factory = registration_db
    response = await register(registration_payload())
    assert response.status_code == 201, response.text
    user_id = UUID(response.json()["id"])

    async with factory() as session:
        stmt = (
            select(EmailVerificationToken.id, EmailVerificationOutbox.encrypted_payload)
            .join(EmailVerificationOutbox)
            .where(EmailVerificationToken.user_id == user_id)
        )
        token_id, encrypted_payload = (await session.execute(stmt)).one()
    raw_token = EmailPayloadCipher(outbox_key).decrypt(encrypted_payload).token

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        yield client, factory, user_id, token_id, raw_token


async def test_verify_email_accepts_json_and_rejects_reuse(email_confirmation_api) -> None:
    client, factory, user_id, token_id, raw_token = email_confirmation_api
    path = "/users/verify-email"

    response = await client.post(path, json={"token": raw_token})
    assert response.status_code == 204, response.text
    assert response.content == b""

    repeated = await client.post(path, json={"token": raw_token})
    assert repeated.status_code == 400
    assert repeated.json() == {"detail": "Invalid token"}

    async with factory() as session:
        user = await session.get(User, user_id)
        token = await session.get(EmailVerificationToken, token_id)
        assert user is not None and token is not None
        assert user.status is UserStatus.ACTIVE
        assert user.email_verified_at is not None
        assert user.email_verified_at == token.used_at


async def test_verify_email_rejects_token_in_query(email_confirmation_api) -> None:
    client, factory, user_id, _, raw_token = email_confirmation_api

    response = await client.post("/users/verify-email", params={"token": raw_token})
    assert response.status_code == 422

    async with factory() as session:
        user = await session.get(User, user_id)
        assert user is not None
        assert user.status is UserStatus.PENDING


async def test_verify_email_rejects_expired_token(email_confirmation_api) -> None:
    client, factory, user_id, token_id, raw_token = email_confirmation_api
    async with factory.begin() as session:
        token = await session.get(EmailVerificationToken, token_id)
        assert token is not None
        token.expires_at = datetime.now(UTC) - timedelta(seconds=1)

    response = await client.post("/users/verify-email", json={"token": raw_token})
    assert response.status_code == 400

    async with factory() as session:
        user = await session.get(User, user_id)
        token = await session.get(EmailVerificationToken, token_id)
        assert user is not None and token is not None
        assert user.status is UserStatus.PENDING
        assert token.used_at is None


async def test_verify_email_rolls_back_when_user_is_suspended(email_confirmation_api) -> None:
    client, factory, user_id, token_id, raw_token = email_confirmation_api
    async with factory.begin() as session:
        user = await session.get(User, user_id)
        assert user is not None
        user.status = UserStatus.SUSPENDED

    response = await client.post("/users/verify-email", json={"token": raw_token})
    assert response.status_code == 400

    async with factory() as session:
        user = await session.get(User, user_id)
        token = await session.get(EmailVerificationToken, token_id)
        assert user is not None and token is not None
        assert user.status is UserStatus.SUSPENDED
        assert user.email_verified_at is None
        assert token.used_at is None


async def test_concurrent_verify_email_requests_have_one_success(email_confirmation_api) -> None:
    client, _, _, _, raw_token = email_confirmation_api
    async with asyncio.timeout(5):
        responses = await asyncio.gather(
            client.post("/users/verify-email", json={"token": raw_token}),
            client.post("/users/verify-email", json={"token": raw_token}),
        )

    assert sorted(response.status_code for response in responses) == [204, 400]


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


@pytest.fixture
async def token_to_consume(verification_outbox_job):
    factory, token_id, _ = verification_outbox_job
    now = datetime(2030, 1, 1, tzinfo=UTC)
    async with factory.begin() as session:
        token = await session.get(EmailVerificationToken, token_id)
        assert token is not None
        token.expires_at = now + timedelta(minutes=30)
        user_id, token_hash = token.user_id, token.token_hash
    return factory, token_id, user_id, token_hash, now


async def test_consume_returns_user_id_and_only_works_once(token_to_consume) -> None:
    factory, token_id, user_id, token_hash, now = token_to_consume
    async with factory.begin() as session:
        repository = EmailVerificationTokenRepository(session)
        assert await repository.consume(token_hash=token_hash, now=now) == user_id

    async with factory.begin() as session:
        assert (
            await EmailVerificationTokenRepository(session).consume(
                token_hash=token_hash, now=now + timedelta(seconds=1)
            )
            is None
        )
        saved_token = await session.get(EmailVerificationToken, token_id)
        assert saved_token is not None
        assert saved_token.used_at == now


@pytest.mark.parametrize("expiration_offset", [timedelta(0), -timedelta(seconds=1)])
async def test_consume_rejects_expired_token(token_to_consume, expiration_offset) -> None:
    factory, token_id, _, token_hash, now = token_to_consume
    async with factory.begin() as session:
        token = await session.get(EmailVerificationToken, token_id)
        assert token is not None
        token.expires_at = now + expiration_offset

        assert (
            await EmailVerificationTokenRepository(session).consume(token_hash=token_hash, now=now)
            is None
        )

    async with factory() as session:
        saved_token = await session.get(EmailVerificationToken, token_id)
        assert saved_token is not None
        assert saved_token.used_at is None


async def test_consume_ignores_unknown_hash(token_to_consume) -> None:
    factory, token_id, _, _, now = token_to_consume
    async with factory.begin() as session:
        assert (
            await EmailVerificationTokenRepository(session).consume(
                token_hash=sha256(b"unknown-token").hexdigest(), now=now
            )
            is None
        )

    async with factory() as session:
        saved_token = await session.get(EmailVerificationToken, token_id)
        assert saved_token is not None
        assert saved_token.used_at is None


async def test_consume_is_reverted_when_caller_rolls_back(token_to_consume) -> None:
    factory, _, user_id, token_hash, now = token_to_consume
    async with factory() as session:
        repository = EmailVerificationTokenRepository(session)
        assert await repository.consume(token_hash=token_hash, now=now) == user_id
        await session.rollback()

    async with factory.begin() as session:
        repository = EmailVerificationTokenRepository(session)
        assert await repository.consume(token_hash=token_hash, now=now) == user_id


async def test_concurrent_consume_has_one_winner(token_to_consume) -> None:
    factory, _, user_id, token_hash, now = token_to_consume
    start = asyncio.Barrier(2)

    async def consume() -> UUID | None:
        async with factory.begin() as session:
            await session.connection()
            await start.wait()
            return await EmailVerificationTokenRepository(session).consume(
                token_hash=token_hash, now=now
            )

    async with asyncio.timeout(5):
        results = await asyncio.gather(consume(), consume())

    assert results.count(user_id) == 1
    assert results.count(None) == 1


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


@pytest.mark.parametrize("limit", [0, 1, 2, 10])
async def test_list_ready_filters_and_orders_jobs_before_limiting(registration_db, limit) -> None:
    register, factory = registration_db
    response = await register(registration_payload())
    assert response.status_code == 201, response.text
    user_id = UUID(response.json()["id"])

    # Keep the test clock before the job that registration itself creates.
    now = datetime(2000, 1, 1, tzinfo=UTC)
    before = now - timedelta(seconds=1)
    after = now + timedelta(seconds=1)
    first_at_boundary, second_at_boundary, oldest, sent, future = sorted(uuid7() for _ in range(5))
    job_data = [
        (second_at_boundary, now, None),
        (future, after, None),
        (oldest, before, None),
        (sent, before, before),
        (first_at_boundary, now, None),
    ]

    async with factory.begin() as session:
        for job_id, available_at, sent_at in job_data:
            token = EmailVerificationToken(
                id=uuid7(),
                user_id=user_id,
                token_hash=uuid4().hex + uuid4().hex,
                expires_at=after,
            )
            session.add(token)
            await session.flush()
            session.add(
                EmailVerificationOutbox(
                    id=job_id,
                    token_id=token.id,
                    encrypted_payload=b"test-ciphertext",
                    available_at=available_at,
                    sent_at=sent_at,
                )
            )

    async with factory() as session:
        jobs = await EmailVerificationOutboxRepository(session).list_ready(now=now, limit=limit)

    expected = [oldest, first_at_boundary, second_at_boundary]
    assert [job.id for job in jobs] == expected[:limit]


@pytest.fixture
async def ready_outbox_jobs(verification_outbox_job):
    factory, token_id, _ = verification_outbox_job
    now = datetime(2000, 1, 1, tzinfo=UTC)

    async with factory.begin() as session:
        token = await session.get(EmailVerificationToken, token_id)
        assert token is not None
        owner_tokens = select(EmailVerificationToken.id).where(
            EmailVerificationToken.user_id == token.user_id
        )
        job_ids = await session.scalars(
            update(EmailVerificationOutbox)
            .where(EmailVerificationOutbox.token_id.in_(owner_tokens))
            .values(available_at=now)
            .returning(EmailVerificationOutbox.id)
        )
        first_id, second_id = sorted(job_ids)

    return factory, now, first_id, second_id


async def test_claim_ready_skips_job_locked_by_another_session(ready_outbox_jobs) -> None:
    factory, now, first_id, second_id = ready_outbox_jobs
    reservation_for = timedelta(seconds=30)

    async with factory.begin() as first_session:
        first_repo = EmailVerificationOutboxRepository(first_session)
        first_jobs = await first_repo.claim_ready(now=now, limit=1, reservation_for=reservation_for)
        assert [job.id for job in first_jobs] == [first_id]

        async with asyncio.timeout(3):
            async with factory.begin() as second_session:
                second_repo = EmailVerificationOutboxRepository(second_session)
                second_jobs = await second_repo.claim_ready(
                    now=now, limit=1, reservation_for=reservation_for
                )
                assert [job.id for job in second_jobs] == [second_id]


async def test_claim_ready_persists_reservation_and_reclaims_on_expiry(ready_outbox_jobs) -> None:
    factory, now, first_id, second_id = ready_outbox_jobs
    reservation_for = timedelta(seconds=30)
    expires_at = now + reservation_for

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        (job,) = await repository.claim_ready(now=now, limit=1, reservation_for=reservation_for)
        assert job.id == first_id
        reservation_id = job.reservation_id
        assert reservation_id is not None

    async with factory.begin() as session:
        saved_job = await session.get(EmailVerificationOutbox, first_id)
        assert saved_job is not None
        assert saved_job.reservation_id == reservation_id
        assert saved_job.reserved_until == expires_at
        repository = EmailVerificationOutboxRepository(session)
        jobs = await repository.claim_ready(
            now=expires_at - timedelta(microseconds=1), limit=2, reservation_for=reservation_for
        )
        assert [job.id for job in jobs] == [second_id]

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        (job,) = await repository.claim_ready(
            now=expires_at, limit=1, reservation_for=reservation_for
        )
        assert job.id == first_id
        assert job.reservation_id is not None
        assert job.reservation_id != reservation_id
        assert job.reserved_until == expires_at + reservation_for


async def test_claim_ready_checks_the_expiry_of_each_jobs_token(registration_db) -> None:
    register, factory = registration_db
    response = await register(registration_payload())
    assert response.status_code == 201, response.text
    user_id = UUID(response.json()["id"])
    # The registration job is scheduled later than this fixed test clock.
    now = datetime(2000, 1, 1, tzinfo=UTC)
    token_expiries = (now - timedelta(microseconds=1), now, now + timedelta(microseconds=1))
    job_ids = []

    async with factory.begin() as session:
        for position, expires_at in enumerate(token_expiries):
            token = EmailVerificationToken(
                id=uuid7(),
                user_id=user_id,
                token_hash=uuid4().hex + uuid4().hex,
                expires_at=expires_at,
            )
            session.add(token)
            await session.flush()
            job = EmailVerificationOutbox(
                id=uuid7(),
                token_id=token.id,
                encrypted_payload=b"test-ciphertext",
                available_at=now - timedelta(seconds=len(token_expiries) - position),
            )
            session.add(job)
            job_ids.append(job.id)

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        jobs = await repository.claim_ready(now=now, limit=1, reservation_for=timedelta(seconds=30))
        assert [job.id for job in jobs] == [job_ids[-1]]

    async with factory() as session:
        for job_id in job_ids[:-1]:
            job = await session.get(EmailVerificationOutbox, job_id)
            assert job is not None
            assert job.reservation_id is None
            assert job.reserved_until is None


async def test_mark_sent_persists_timestamp_and_clears_reservation(ready_outbox_jobs) -> None:
    factory, now, job_id, _ = ready_outbox_jobs
    sent_at = now + timedelta(seconds=1)

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        (job,) = await repository.claim_ready(
            now=now, limit=1, reservation_for=timedelta(seconds=30)
        )
        reservation_id = job.reservation_id
        assert reservation_id is not None

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        assert await repository.mark_sent(job_id=job_id, reservation_id=reservation_id, now=sent_at)

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        assert not await repository.mark_sent(
            job_id=job_id, reservation_id=reservation_id, now=sent_at + timedelta(seconds=1)
        )
        saved_job = await session.get(EmailVerificationOutbox, job_id)
        assert saved_job is not None
        assert saved_job.sent_at == sent_at
        assert saved_job.reservation_id is None
        assert saved_job.reserved_until is None


async def test_mark_sent_rejects_wrong_expired_and_superseded_reservations(
    ready_outbox_jobs,
) -> None:
    factory, now, job_id, _ = ready_outbox_jobs
    reservation_for = timedelta(seconds=30)
    expires_at = now + reservation_for

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        (job,) = await repository.claim_ready(now=now, limit=1, reservation_for=reservation_for)
        reservation_id = job.reservation_id
        assert reservation_id is not None

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        assert not await repository.mark_sent(job_id=job_id, reservation_id=uuid7(), now=now)
        assert not await repository.mark_sent(
            job_id=job_id, reservation_id=reservation_id, now=expires_at
        )
        (reclaimed,) = await repository.claim_ready(
            now=expires_at, limit=1, reservation_for=reservation_for
        )
        assert reclaimed.id == job_id
        current_reservation_id = reclaimed.reservation_id
        assert current_reservation_id is not None
        assert current_reservation_id != reservation_id

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        assert not await repository.mark_sent(
            job_id=job_id, reservation_id=reservation_id, now=expires_at
        )
        saved_job = await session.get(EmailVerificationOutbox, job_id)
        assert saved_job is not None
        assert saved_job.sent_at is None
        assert saved_job.reservation_id == current_reservation_id
        assert saved_job.reserved_until == expires_at + reservation_for


async def test_schedule_retry_releases_job_until_retry_time(ready_outbox_jobs) -> None:
    factory, now, job_id, other_job_id = ready_outbox_jobs
    reservation_for = timedelta(seconds=30)
    retry_at = now + timedelta(minutes=2)

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        (job,) = await repository.claim_ready(now=now, limit=1, reservation_for=reservation_for)
        assert job.id == job_id
        reservation_id = job.reservation_id
        assert reservation_id is not None

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        assert await repository.schedule_retry(
            job_id=job_id, reservation_id=reservation_id, now=now, retry_at=retry_at
        )

    async with factory.begin() as session:
        saved_job = await session.get(EmailVerificationOutbox, job_id)
        assert saved_job is not None
        assert saved_job.attempts == 1
        assert saved_job.available_at == retry_at
        assert saved_job.sent_at is None
        assert saved_job.reservation_id is None
        assert saved_job.reserved_until is None
        repository = EmailVerificationOutboxRepository(session)
        jobs = await repository.claim_ready(
            now=retry_at - timedelta(microseconds=1), limit=2, reservation_for=reservation_for
        )
        assert [job.id for job in jobs] == [other_job_id]

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        (job,) = await repository.claim_ready(
            now=retry_at, limit=1, reservation_for=reservation_for
        )
        assert job.id == job_id
        assert job.reservation_id is not None
        assert job.reservation_id != reservation_id
        assert job.attempts == 1


async def test_schedule_retry_rejects_expired_and_superseded_reservations(
    ready_outbox_jobs,
) -> None:
    factory, now, job_id, _ = ready_outbox_jobs
    reservation_for = timedelta(seconds=30)
    expires_at = now + reservation_for
    retry_at = expires_at + timedelta(minutes=1)

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        (job,) = await repository.claim_ready(now=now, limit=1, reservation_for=reservation_for)
        old_reservation_id = job.reservation_id
        assert old_reservation_id is not None

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        assert not await repository.schedule_retry(
            job_id=job_id, reservation_id=old_reservation_id, now=expires_at, retry_at=retry_at
        )
        (job,) = await repository.claim_ready(
            now=expires_at, limit=1, reservation_for=reservation_for
        )
        assert job.id == job_id
        current_reservation_id = job.reservation_id
        assert current_reservation_id is not None
        assert current_reservation_id != old_reservation_id

    async with factory.begin() as session:
        repository = EmailVerificationOutboxRepository(session)
        assert not await repository.schedule_retry(
            job_id=job_id, reservation_id=old_reservation_id, now=expires_at, retry_at=retry_at
        )
        saved_job = await session.get(EmailVerificationOutbox, job_id)
        assert saved_job is not None
        assert saved_job.attempts == 0
        assert saved_job.available_at == now
        assert saved_job.reservation_id == current_reservation_id
        assert saved_job.reserved_until == expires_at + reservation_for


@pytest.fixture
async def registered_delivery_job(registration_db):
    register, factory = registration_db
    payload = registration_payload()
    response = await register(payload)
    assert response.status_code == 201, response.text
    user_id = UUID(response.json()["id"])
    claimed_at = datetime(2000, 1, 1, tzinfo=UTC)

    async with factory.begin() as session:
        token_query = select(EmailVerificationToken).where(
            EmailVerificationToken.user_id == user_id
        )
        token = (await session.scalars(token_query)).one()
        job_query = select(EmailVerificationOutbox).where(
            EmailVerificationOutbox.token_id == token.id
        )
        job = (await session.scalars(job_query)).one()
        job.available_at = claimed_at
        job_id = job.id
        token_hash = token.token_hash

    return factory, payload["email"], job_id, token_hash, claimed_at


async def test_delivery_sends_after_claim_commit_and_records_success(
    registered_delivery_job, outbox_key
) -> None:
    factory, email, job_id, token_hash, claimed_at = registered_delivery_job
    sent_at = claimed_at + timedelta(seconds=1)

    async def check_committed_claim(*, recipient: str, token: str) -> None:
        assert recipient == email
        assert sha256(token.encode("utf-8")).hexdigest() == token_hash
        async with factory() as session:
            claimed_job = await session.get(EmailVerificationOutbox, job_id)
            assert claimed_job is not None
            assert claimed_job.reservation_id is not None
            assert claimed_job.reserved_until is not None
            assert claimed_job.reserved_until > claimed_at
            assert claimed_job.sent_at is None

    sender = create_autospec(VerificationEmailSender, instance=True)
    sender.send_verification.side_effect = check_committed_claim
    clock = iter((claimed_at, claimed_at, sent_at)).__next__
    service = EmailVerificationDeliveryService(
        factory, clock, EmailPayloadCipher(outbox_key), sender
    )

    assert await service.run_once()

    sender.send_verification.assert_awaited_once()
    async with factory() as session:
        saved_job = await session.get(EmailVerificationOutbox, job_id)
        assert saved_job is not None
        assert saved_job.sent_at == sent_at
        assert saved_job.reservation_id is None
        assert saved_job.reserved_until is None


async def test_delivery_retries_temporary_failure_only_when_due(
    registered_delivery_job, outbox_key
) -> None:
    factory, email, job_id, token_hash, claimed_at = registered_delivery_job
    failed_at = claimed_at + timedelta(seconds=1)
    retry_at = failed_at + timedelta(seconds=15)
    sent_at = retry_at + timedelta(seconds=1)
    clock = iter(
        (
            claimed_at,
            claimed_at,
            failed_at,
            retry_at - timedelta(microseconds=1),
            retry_at,
            retry_at,
            sent_at,
        )
    )
    sender = create_autospec(VerificationEmailSender, instance=True)
    sender.send_verification.side_effect = [TemporaryEmailDeliveryError("try again"), None]
    service = EmailVerificationDeliveryService(
        factory, clock.__next__, EmailPayloadCipher(outbox_key), sender
    )

    assert not await service.run_once()

    async with factory() as session:
        job = await session.get(EmailVerificationOutbox, job_id)
        assert job is not None
        assert job.attempts == 1
        assert job.available_at == retry_at
        assert job.reservation_id is None
        assert job.reserved_until is None
        assert job.sent_at is None

    assert not await service.run_once()
    sender.send_verification.assert_awaited_once()

    assert await service.run_once()
    first_call, retry_call = sender.send_verification.await_args_list
    assert first_call == retry_call
    assert retry_call.kwargs["recipient"] == email
    assert sha256(retry_call.kwargs["token"].encode("utf-8")).hexdigest() == token_hash

    async with factory() as session:
        job = await session.get(EmailVerificationOutbox, job_id)
        assert job is not None
        assert job.sent_at == sent_at
        assert job.attempts == 1


async def test_delivery_skips_token_that_expires_after_claim(
    registered_delivery_job, outbox_key
) -> None:
    factory, _, job_id, _, claimed_at = registered_delivery_job
    expires_at = claimed_at + timedelta(seconds=1)

    async with factory.begin() as session:
        job = await session.get(EmailVerificationOutbox, job_id)
        assert job is not None
        token = await session.get(EmailVerificationToken, job.token_id)
        assert token is not None
        token.expires_at = expires_at

    sender = create_autospec(VerificationEmailSender, instance=True)
    clock = iter((claimed_at, expires_at)).__next__
    service = EmailVerificationDeliveryService(
        factory, clock, EmailPayloadCipher(outbox_key), sender
    )

    assert not await service.run_once()

    sender.send_verification.assert_not_awaited()
    async with factory() as session:
        job = await session.get(EmailVerificationOutbox, job_id)
        assert job is not None
        assert job.reservation_id is not None
        assert job.sent_at is None


async def test_delivery_skips_token_deleted_after_claim(
    registered_delivery_job, outbox_key, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory, _, job_id, _, claimed_at = registered_delivery_job
    original_get_expired = EmailVerificationTokenRepository.get_expired

    async def read_after_delete(
        repository: EmailVerificationTokenRepository, token_id: UUID
    ) -> datetime | None:
        async with factory.begin() as session:
            job = await session.get(EmailVerificationOutbox, job_id)
            assert job is not None
            assert job.reservation_id is not None
            await session.execute(
                delete(EmailVerificationToken).where(EmailVerificationToken.id == token_id)
            )
        return await original_get_expired(repository, token_id)

    monkeypatch.setattr(EmailVerificationTokenRepository, "get_expired", read_after_delete)
    sender = create_autospec(VerificationEmailSender, instance=True)
    service = EmailVerificationDeliveryService(
        factory, lambda: claimed_at, EmailPayloadCipher(outbox_key), sender
    )

    assert not await service.run_once()

    sender.send_verification.assert_not_awaited()
    async with factory() as session:
        assert await session.get(EmailVerificationOutbox, job_id) is None


async def test_registration_commits_user_token_and_outbox_job(registration_db, outbox_key) -> None:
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
        job_query = select(EmailVerificationOutbox).where(
            EmailVerificationOutbox.token_id == saved_token.id
        )
        job = (await session.scalars(job_query)).one()
        assert job.sent_at is None
        assert job.reservation_id is None
        assert job.reserved_until is None
        notice = EmailPayloadCipher(outbox_key).decrypt(job.encrypted_payload)
        assert notice.recipient == payload["email"]
        assert sha256(notice.token.encode("utf-8")).hexdigest() == saved_token.token_hash
        assert notice.token not in response.text


async def test_registration_rolls_back_all_records_if_outbox_write_fails(
    registration_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    register, factory = registration_db
    original_add_job = EmailVerificationOutboxRepository.add_email_job
    inserted_jobs: list[tuple[UUID, UUID]] = []

    async def add_job_then_fail(
        repository: EmailVerificationOutboxRepository, job: EmailVerificationOutbox
    ) -> EmailVerificationOutbox:
        saved_job = await original_add_job(repository, job)
        inserted_jobs.append((saved_job.token_id, saved_job.id))
        raise RuntimeError("outbox write failed after flush")

    monkeypatch.setattr(EmailVerificationOutboxRepository, "add_email_job", add_job_then_fail)
    payload = registration_payload()

    response = await register(payload)

    assert response.status_code == 500, response.text
    ((token_id, job_id),) = inserted_jobs
    async with factory() as session:
        assert await session.scalar(select(User.id).where(User.email == payload["email"])) is None
        assert await session.get(EmailVerificationToken, token_id) is None
        assert await session.get(EmailVerificationOutbox, job_id) is None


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
        token_id = (await session.scalars(token_query)).one()
        job_query = select(EmailVerificationOutbox.id).where(
            EmailVerificationOutbox.token_id == token_id
        )
        (await session.scalars(job_query)).one()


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
