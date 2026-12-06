from base64 import urlsafe_b64decode, urlsafe_b64encode

import pytest
from cryptography.fernet import Fernet, InvalidToken

from app.core.email_payload import EmailPayload, EmailPayloadCipher


def test_email_payload_can_be_decrypted_by_another_instance_with_same_key() -> None:
    key = Fernet.generate_key().decode("ascii")
    sender = EmailPayloadCipher(key)
    worker = EmailPayloadCipher(key)
    notice = EmailPayload(recipient="anna@example.com", token="sample-verification-token")

    encrypted_payload = sender.encrypt(notice)

    assert worker.decrypt(encrypted_payload) == notice


def test_email_payload_cannot_be_decrypted_with_different_key() -> None:
    sender = EmailPayloadCipher(Fernet.generate_key().decode("ascii"))
    worker = EmailPayloadCipher(Fernet.generate_key().decode("ascii"))
    notice = EmailPayload(recipient="anna@example.com", token="sample-verification-token")

    encrypted_payload = sender.encrypt(notice)

    with pytest.raises(InvalidToken):
        worker.decrypt(encrypted_payload)


def test_email_payload_rejects_modified_ciphertext() -> None:
    cipher = EmailPayloadCipher(Fernet.generate_key().decode("ascii"))
    notice = EmailPayload(recipient="anna@example.com", token="sample-verification-token")
    encrypted_payload = cipher.encrypt(notice)
    raw_payload = bytearray(urlsafe_b64decode(encrypted_payload))
    raw_payload[-1] ^= 1
    modified_payload = urlsafe_b64encode(raw_payload)

    with pytest.raises(InvalidToken):
        cipher.decrypt(modified_payload)
