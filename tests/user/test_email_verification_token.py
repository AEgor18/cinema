from datetime import UTC, datetime, timedelta
from hashlib import sha256
from unittest.mock import create_autospec
from uuid import uuid7

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.email_payload import EmailPayloadCipher
from app.models.email_verification_token import EmailVerificationToken
from app.repositories.email_verification_outbox import EmailVerificationOutboxRepository
from app.repositories.email_verification_token import EmailVerificationTokenRepository
from app.services.email_verification_token import EmailVerificationTokenService

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_issue_stores_hash_and_queues_encrypted_token() -> None:
    repository = create_autospec(EmailVerificationTokenRepository, instance=True)
    outbox = create_autospec(EmailVerificationOutboxRepository, instance=True)
    cipher = EmailPayloadCipher(Fernet.generate_key().decode("ascii"))
    user_id = uuid7()
    token_id = uuid7()
    address = "test@example.com"
    repository.add_email_token.return_value = EmailVerificationToken(id=token_id)
    service = EmailVerificationTokenService(repository, outbox, cipher)

    before = datetime.now(UTC)
    await service.issue(user_id, address)
    after = datetime.now(UTC)

    repository.add_email_token.assert_awaited_once()
    saved_token = repository.add_email_token.await_args.args[0]
    outbox.add_email_job.assert_awaited_once()
    queued_job = outbox.add_email_job.await_args.args[0]
    assert queued_job.token_id == token_id
    notice = cipher.decrypt(queued_job.encrypted_payload)
    assert notice.recipient == address
    assert notice.token
    assert saved_token.user_id == user_id
    assert saved_token.token_hash == sha256(notice.token.encode("utf-8")).hexdigest()
    assert saved_token.token_hash != notice.token
    assert saved_token.used_at is None
    assert before + timedelta(minutes=30) <= saved_token.expires_at <= after + timedelta(minutes=30)


async def test_issue_propagates_storage_error() -> None:
    repository = create_autospec(EmailVerificationTokenRepository, instance=True)
    outbox = create_autospec(EmailVerificationOutboxRepository, instance=True)
    cipher = EmailPayloadCipher(Fernet.generate_key().decode("ascii"))
    repository.add_email_token.side_effect = RuntimeError("storage unavailable")
    service = EmailVerificationTokenService(repository, outbox, cipher)

    with pytest.raises(RuntimeError, match="storage unavailable"):
        await service.issue(uuid7(), "test@example.com")

    outbox.add_email_job.assert_not_awaited()


async def test_add_email_token_flushes_without_committing() -> None:
    session = create_autospec(AsyncSession, instance=True)
    token = EmailVerificationToken(
        user_id=uuid7(),
        token_hash=sha256(b"test-token").hexdigest(),
        expires_at=datetime.now(UTC) + timedelta(minutes=30),
    )

    saved_token = await EmailVerificationTokenRepository(session).add_email_token(token)

    assert saved_token is token
    session.add.assert_called_once_with(token)
    session.flush.assert_awaited_once()
    session.commit.assert_not_awaited()
