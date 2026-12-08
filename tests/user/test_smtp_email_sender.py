import ssl
from unittest.mock import MagicMock, call
from urllib.parse import parse_qs, urlsplit

import pytest

from app.adapters import smtp_email
from app.services.email_verification_delivery import VerificationEmailSender


@pytest.fixture
def smtp_sender(monkeypatch: pytest.MonkeyPatch):
    smtp = MagicMock()
    monkeypatch.setattr(smtp_email.smtplib, "SMTP", smtp)
    sender: VerificationEmailSender = smtp_email.SmtpEmailSender(
        host="smtp.example.com",
        port=587,
        username="sender@example.com",
        password="test-app-password",
        base_url="https://cinema.example.com/",
    )
    return sender, smtp, smtp.return_value.__enter__.return_value


@pytest.mark.anyio
async def test_sender_starts_tls_and_sends_verification_link(smtp_sender) -> None:
    sender, smtp, client = smtp_sender
    token = "check+this/token &=value"

    await sender.send_verification(recipient="viewer@example.com", token=token)

    smtp.assert_called_once_with("smtp.example.com", 587, timeout=10)
    context = client.starttls.call_args.kwargs["context"]
    assert isinstance(context, ssl.SSLContext)
    assert context.check_hostname
    assert context.verify_mode == ssl.CERT_REQUIRED
    message = client.send_message.call_args.args[0]
    assert client.mock_calls == [
        call.starttls(context=context),
        call.ehlo(),
        call.login("sender@example.com", "test-app-password"),
        call.send_message(message),
    ]
    assert message["From"] == "sender@example.com"
    assert message["To"] == "viewer@example.com"
    assert message["Subject"] == "Подтвердите почту"
    link = urlsplit(message.get_content().split()[-1])
    assert (link.scheme, link.netloc, link.path) == (
        "https",
        "cinema.example.com",
        "/verify-email",
    )
    assert parse_qs(link.query) == {"token": [token]}


@pytest.mark.anyio
async def test_sender_does_not_authenticate_or_send_if_tls_fails(smtp_sender) -> None:
    sender, smtp, client = smtp_sender
    client.starttls.side_effect = ssl.SSLError("TLS setup failed")

    with pytest.raises(ssl.SSLError, match="TLS setup failed"):
        await sender.send_verification(recipient="viewer@example.com", token="sample-token")

    client.login.assert_not_called()
    client.send_message.assert_not_called()
    smtp.return_value.__exit__.assert_called_once()
