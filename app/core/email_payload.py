import json
from dataclasses import asdict, dataclass

from cryptography.fernet import Fernet


class EmailPayloadCipher:
    def __init__(self, key: str) -> None:
        self._cipher = Fernet(key)

    def encrypt(self, notice: EmailPayload) -> bytes:
        payload = json.dumps(asdict(notice)).encode("utf-8")
        return self._cipher.encrypt(payload)

    def decrypt(self, payload: bytes) -> EmailPayload:
        data = self._cipher.decrypt(payload)
        notice = json.loads(data)

        return EmailPayload(recipient=notice["recipient"], token=notice["token"])


@dataclass
class EmailPayload:
    recipient: str
    token: str
