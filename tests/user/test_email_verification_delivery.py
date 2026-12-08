from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, create_autospec
from uuid import uuid7

import pytest

from app.core.email_payload import EmailPayloadCipher
from app.models.email_verification_outbox import EmailVerificationOutbox
from app.repositories.email_verification_outbox import EmailVerificationOutboxRepository
from app.services.email_verification_delivery import (
    EmailVerificationDeliveryService,
    VerificationEmailSender,
)


@pytest.fixture
def delivery_service(monkeypatch: pytest.MonkeyPatch):
    claim = AsyncMock()
    monkeypatch.setattr(EmailVerificationOutboxRepository, "claim_ready", claim)
    sender = create_autospec(VerificationEmailSender, instance=True)
    cipher = create_autospec(EmailPayloadCipher, instance=True)
    service = EmailVerificationDeliveryService(
        MagicMock(), lambda: datetime(2000, 1, 1, tzinfo=UTC), cipher, sender
    )
    return service, claim, cipher, sender


@pytest.mark.anyio
async def test_run_once_returns_false_when_queue_is_empty(delivery_service) -> None:
    service, claim, cipher, sender = delivery_service
    claim.return_value = []

    assert not await service.run_once()

    cipher.decrypt.assert_not_called()
    sender.send_verification.assert_not_awaited()


@pytest.mark.anyio
async def test_run_once_does_not_send_without_reservation_id(delivery_service) -> None:
    service, claim, cipher, sender = delivery_service
    claim.return_value = [
        EmailVerificationOutbox(token_id=uuid7(), reservation_id=None, encrypted_payload=b"test")
    ]

    with pytest.raises(RuntimeError, match="reservation ID"):
        await service.run_once()

    cipher.decrypt.assert_not_called()
    sender.send_verification.assert_not_awaited()
