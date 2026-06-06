"""
Cryptographic primitives for SSH Vault.

Security design:
  - Master password -> PBKDF2-SHA256 (600,000 iterations, OWASP 2023 rec) -> 32-byte key
  - Fernet (AES-128-CBC + HMAC-SHA256) for authenticated encryption
  - 32-byte random salt stored alongside vault (standard practice; secret is the password)
  - Temp files for SSH keys/passwords: 0600 perms, overwritten with random bytes before deletion
"""

import os
import base64

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

# OWASP 2023 recommendation for PBKDF2-SHA256
PBKDF2_ITERATIONS = 600_000


class CryptoError(Exception):
    pass


class WrongPasswordError(CryptoError):
    pass


def generate_salt() -> bytes:
    return os.urandom(32)


def derive_key(password: str, salt: bytes) -> bytes:
    """Derive a Fernet-compatible key from a master password using PBKDF2-SHA256."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))


def encrypt(data: bytes, key: bytes) -> bytes:
    return Fernet(key).encrypt(data)


def decrypt(data: bytes, key: bytes) -> bytes:
    try:
        return Fernet(key).decrypt(data)
    except InvalidToken:
        raise WrongPasswordError("Wrong master password or corrupted vault data")
