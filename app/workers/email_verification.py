import asyncio
from datetime import UTC, datetime

from app.core.config import get_email_outbox_settings, get_settings
from app.core.db import make_engine, make_session_factory
from app.core.email_payload import EmailPayloadCipher
from app.services.email_verification_delivery import (
    EmailVerificationDeliveryService,
    VerificationEmailSender,
)


def report_clock() -> datetime:
    return datetime.now(UTC)


async def run_email_verification_worker(
    service: EmailVerificationDeliveryService, *, poll_interval: float
) -> None:
    while True:
        completed = await service.run_once()
        if not completed:
            await asyncio.sleep(poll_interval)


async def serve_emails(sender: VerificationEmailSender) -> None:
    settings = get_settings()
    outbox_settings = get_email_outbox_settings()
    cipher = EmailPayloadCipher(outbox_settings.outbox_encryption_key.get_secret_value())
    engine = make_engine(settings.database_url)

    try:
        factory = make_session_factory(engine)
        service = EmailVerificationDeliveryService(factory, report_clock, cipher, sender)

        await run_email_verification_worker(service, poll_interval=5.0)

    finally:
        await engine.dispose()
