from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass


@dataclass
class EncryptedPayload:


    ciphertext: bytes
    iv: bytes
    salt: bytes
    method: str


def derive_key(password: str, salt: bytes, key_length: int = 32) -> bytes:

    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations=600000, dklen=key_length)


def generate_salt(length: int = 16) -> bytes:

    return secrets.token_bytes(length)


def generate_iv(length: int = 16) -> bytes:

    return secrets.token_bytes(length)
