import asyncio
from datetime import UTC
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, create_autospec

import pytest
from cryptography.fernet import Fernet

from app.services.email_verification_delivery import (
    EmailVerificationDeliveryService,
    VerificationEmailSender,
)
from app.workers import email_verification


@pytest.mark.anyio
async def test_worker_polls_immediately_after_success_and_waits_after_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = create_autospec(EmailVerificationDeliveryService, instance=True)
    service.run_once.side_effect = [True, False, asyncio.CancelledError()]
    sleep = AsyncMock()
    monkeypatch.setattr(email_verification, "asyncio", SimpleNamespace(sleep=sleep))
    calls = Mock()
    calls.attach_mock(service.run_once, "run_once")
    calls.attach_mock(sleep, "sleep")

    with pytest.raises(asyncio.CancelledError):
        await email_verification.run_email_verification_worker(service, poll_interval=5.0)

    assert calls.mock_calls == [call.run_once(), call.run_once(), call.sleep(5.0), call.run_once()]
    sleep.assert_awaited_once_with(5.0)


@pytest.mark.anyio
async def test_worker_can_be_cancelled_while_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    service = create_autospec(EmailVerificationDeliveryService, instance=True)
    service.run_once.return_value = False
    sleep_started = asyncio.Event()

    async def wait_for_cancellation(interval: float) -> None:
        sleep_started.set()
        await asyncio.sleep(interval)

    monkeypatch.setattr(email_verification, "asyncio", SimpleNamespace(sleep=wait_for_cancellation))
    task = asyncio.create_task(
        email_verification.run_email_verification_worker(service, poll_interval=60.0)
    )
    try:
        async with asyncio.timeout(2):
            await sleep_started.wait()
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    service.run_once.assert_awaited_once()


@pytest.fixture
def worker_engine(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CINEMA_DATABASE_URL", "postgresql+asyncpg://test:test@localhost/cinema")
    monkeypatch.setenv("CINEMA_OUTBOX_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    engine = Mock(dispose=AsyncMock())
    create_engine = Mock(return_value=engine)
    monkeypatch.setattr(email_verification, "make_engine", create_engine)
    return create_engine, engine


@pytest.mark.anyio
async def test_serve_emails_does_not_create_engine_if_cipher_setup_fails(
    worker_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_engine, _ = worker_engine
    monkeypatch.setattr(
        email_verification, "EmailPayloadCipher", Mock(side_effect=RuntimeError("cipher setup"))
    )
    sender = create_autospec(VerificationEmailSender, instance=True)

    with pytest.raises(RuntimeError, match="cipher setup"):
        await email_verification.serve_emails(sender)

    create_engine.assert_not_called()


@pytest.mark.anyio
async def test_serve_emails_disposes_engine_when_cancelled(
    worker_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_engine, engine = worker_engine
    factory = Mock()
    monkeypatch.setattr(email_verification, "make_session_factory", Mock(return_value=factory))
    build_service = Mock(wraps=EmailVerificationDeliveryService)
    monkeypatch.setattr(email_verification, "EmailVerificationDeliveryService", build_service)
    run_worker = AsyncMock(side_effect=asyncio.CancelledError())
    monkeypatch.setattr(email_verification, "run_email_verification_worker", run_worker)
    sender = create_autospec(VerificationEmailSender, instance=True)

    with pytest.raises(asyncio.CancelledError):
        await email_verification.serve_emails(sender)

    create_engine.assert_called_once_with("postgresql+asyncpg://test:test@localhost/cinema")
    session_factory, clock, _, wired_sender = build_service.call_args.args
    assert session_factory is factory
    assert clock().tzinfo is UTC
    assert wired_sender is sender
    run_worker.assert_awaited_once()
    engine.dispose.assert_awaited_once()


@pytest.mark.anyio
async def test_main_starts_worker_with_configured_smtp_sender(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CINEMA_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("CINEMA_SMTP_PORT", "587")
    monkeypatch.setenv("CINEMA_SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("CINEMA_SMTP_PASSWORD", "test-app-password")
    monkeypatch.setenv("CINEMA_MAIL_BASE_URL", "http://localhost:3005")
    build_sender = Mock()
    serve_emails = AsyncMock()
    monkeypatch.setattr(email_verification, "SmtpEmailSender", build_sender)
    monkeypatch.setattr(email_verification, "serve_emails", serve_emails)

    await email_verification.main()

    build_sender.assert_called_once_with(
        host="smtp.example.com",
        port=587,
        username="sender@example.com",
        password="test-app-password",
        base_url="http://localhost:3005/",
    )
    serve_emails.assert_awaited_once_with(build_sender.return_value)
