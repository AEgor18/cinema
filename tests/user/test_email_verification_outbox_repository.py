from unittest.mock import create_autospec
from uuid import uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.email_verification_outbox import EmailVerificationOutbox
from app.repositories.email_verification_outbox import EmailVerificationOutboxRepository


@pytest.mark.anyio
async def test_add_email_job_flushes_without_committing() -> None:
    session = create_autospec(AsyncSession, instance=True)
    job = EmailVerificationOutbox(token_id=uuid7(), encrypted_payload=b"test-ciphertext")

    saved_job = await EmailVerificationOutboxRepository(session).add_email_job(job)

    assert saved_job is job
    session.add.assert_called_once_with(job)
    session.flush.assert_awaited_once()
    session.commit.assert_not_awaited()


@pytest.mark.anyio
async def test_add_email_job_propagates_flush_error() -> None:
    session = create_autospec(AsyncSession, instance=True)
    session.flush.side_effect = RuntimeError("outbox storage unavailable")
    job = EmailVerificationOutbox(token_id=uuid7(), encrypted_payload=b"test-ciphertext")

    with pytest.raises(RuntimeError, match="outbox storage unavailable"):
        await EmailVerificationOutboxRepository(session).add_email_job(job)

    session.rollback.assert_not_awaited()
