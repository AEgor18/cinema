import asyncio
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlencode


class SmtpEmailSender:
    def __init__(
        self, *, host: str, port: int, username: str, password: str, base_url: str
    ) -> None:
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._base_url = base_url.rstrip("/")

    async def send_verification(self, *, recipient: str, token: str) -> None:
        query = urlencode({"token": token})
        link = f"{self._base_url}/verify-email?{query}"

        message = EmailMessage()
        message["From"] = self._username
        message["to"] = recipient
        message["Subject"] = "Подтвердите почту"
        message.set_content(f"Подтвердить: {link}")

        await asyncio.to_thread(self._send, message)

    def _send(self, message: EmailMessage) -> None:
        with smtplib.SMTP(self._host, self._port, timeout=10) as client:
            client.starttls(context=ssl.create_default_context())
            client.ehlo()
            client.login(self._username, self._password)
            client.send_message(message)
