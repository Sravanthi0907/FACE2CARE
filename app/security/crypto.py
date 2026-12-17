"""
Cryptography helpers.

Fernet key is loaded once and cached. Embeddings are JSON-serialised then
Fernet-encrypted before storage so that a compromised database does not
expose biometric data directly.

AADHAAR numbers are NEVER stored — only their HMAC using a secret pepper,
so the system can check consistency but cannot reverse the value.
"""
import os
import hmac
import hashlib
import json
import base64
import logging
from functools import lru_cache

from cryptography.fernet import Fernet

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_fernet() -> Fernet:
    """
    Load Fernet key from environment once and cache it.
    Raises RuntimeError if key is missing or invalid — startup will fail visibly.
    """
    key = os.environ.get("FERNET_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "FERNET_KEY environment variable is not set. "
            "Run 'python manage.py gen-keys' to generate one."
        )
    return Fernet(key.encode())


def encrypt_embeddings(embedding_list: list) -> str:
    """JSON-encode and Fernet-encrypt a list of embeddings; return base64 string."""
    payload = json.dumps(embedding_list).encode()
    encrypted = get_fernet().encrypt(payload)
    # Store as plain string — Fernet output is already URL-safe base64
    return encrypted.decode()


def decrypt_embeddings(enc_str: str) -> list:
    """Decrypt and JSON-decode embeddings."""
    decrypted = get_fernet().decrypt(enc_str.encode())
    return json.loads(decrypted)


def hmac_aadhaar(aadhaar_number: str) -> str:
    """
    One-way HMAC-SHA256 of the Aadhaar number using AADHAAR_PEPPER.
    The pepper must be kept secret — if lost, all Aadhaar HMACs become
    unverifiable and re-enrolment is required.
    """
    pepper = os.environ.get("AADHAAR_PEPPER", "").encode()
    if not pepper:
        raise RuntimeError("AADHAAR_PEPPER is not set.")
    return hmac.new(pepper, aadhaar_number.encode(), hashlib.sha256).hexdigest()


def generate_keys() -> dict:
    """
    Generate a fresh set of secret values.
    Used by manage.py gen-keys — never called at runtime.
    """
    import secrets
    return {
        "SECRET_KEY": secrets.token_hex(32),
        "FERNET_KEY": Fernet.generate_key().decode(),
        "AADHAAR_PEPPER": secrets.token_hex(32),
    }

