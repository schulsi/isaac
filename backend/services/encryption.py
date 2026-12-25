"""
Encryption Service for Sensitive Settings
Uses Fernet symmetric encryption with a key derived from environment secret
"""

import os
import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from typing import Optional
from loguru import logger


# Prefix to identify encrypted values in the database
ENCRYPTED_PREFIX = "enc::"

# Track which values have already warned about decryption failure (avoid log spam)
_decryption_warned: set = set()


def _get_secret_key() -> str:
    from services.secret_backend import BACKEND_FILE, resolve_secret_key

    return resolve_secret_key(os.getenv("ISAAC_SECRET_BACKEND", BACKEND_FILE))


def _get_encryption_key() -> bytes:
    """
    Derive a Fernet key using PBKDF2-HMAC-SHA256 (100k iterations).
    Static salt is acceptable since the input secret is already high-entropy.
    """
    secret_key = _get_secret_key()
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"isaac-farm-assistant-v1",
        iterations=100_000,
    )
    key_bytes = kdf.derive(secret_key.encode())
    return base64.urlsafe_b64encode(key_bytes)


def _get_legacy_key() -> bytes:
    """Legacy key derivation using SHA256 (for backwards compatibility)."""
    secret_key = _get_secret_key()
    key_bytes = hashlib.sha256(secret_key.encode()).digest()
    return base64.urlsafe_b64encode(key_bytes)


def encrypt_value(plaintext: str) -> str:
    """
    Encrypt a plaintext value.
    Returns a string prefixed with 'enc::' to identify it as encrypted.
    """
    if not plaintext:
        return plaintext

    # Don't double-encrypt
    if plaintext.startswith(ENCRYPTED_PREFIX):
        return plaintext

    try:
        key = _get_encryption_key()
        fernet = Fernet(key)
        encrypted = fernet.encrypt(plaintext.encode())
        return ENCRYPTED_PREFIX + encrypted.decode()
    except Exception as e:
        logger.error(f"Failed to encrypt value: {type(e).__name__}")
        raise


def decrypt_value(encrypted_value: str) -> str:
    """
    Decrypt an encrypted value.
    If the value is not encrypted (no prefix), returns it as-is.
    Tries PBKDF2 key first, falls back to legacy SHA256 key for migration.
    """
    if not encrypted_value:
        return encrypted_value

    # Not encrypted - return as-is (backwards compatibility)
    if not encrypted_value.startswith(ENCRYPTED_PREFIX):
        return encrypted_value

    encrypted_part = encrypted_value[len(ENCRYPTED_PREFIX):]

    # Try PBKDF2 key first (current)
    try:
        key = _get_encryption_key()
        fernet = Fernet(key)
        decrypted = fernet.decrypt(encrypted_part.encode())
        return decrypted.decode()
    except InvalidToken:
        pass
    except Exception as e:
        logger.error(f"Unexpected error during decryption: {type(e).__name__}")

    # Fall back to legacy SHA256 key
    try:
        legacy_key = _get_legacy_key()
        fernet = Fernet(legacy_key)
        decrypted = fernet.decrypt(encrypted_part.encode())
        logger.info("Decrypted value using legacy key - will re-encrypt on next write")
        return decrypted.decode()
    except InvalidToken:
        value_hash = encrypted_value[:20]
        if value_hash not in _decryption_warned:
            _decryption_warned.add(value_hash)
            logger.warning("Decryption failed for an encrypted setting - re-enter the value in Settings if the encryption key changed")
        return ""
    except Exception as e:
        logger.error(f"Unexpected error during legacy decryption: {type(e).__name__}")
        return ""


def is_encrypted(value: str) -> bool:
    """Check if a value is encrypted (has the prefix)."""
    return value.startswith(ENCRYPTED_PREFIX) if value else False


# List of setting keys that should be encrypted
ENCRYPTED_SETTINGS = [
    'calendar_password',
    'smtp_password',
    'awn_api_key',
    'awn_app_key',
    'cloudflare_api_token',
    'deepl_api_key',
    'anthropic_api_key',
    'openai_api_key',
]


def should_encrypt(key: str) -> bool:
    """Check if a setting key should be encrypted."""
    return key in ENCRYPTED_SETTINGS


def is_value_decryptable(value: str) -> bool:
    return not is_encrypted(value) or bool(decrypt_value(value))


def verify_secret_key_against_db(db_path):
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(db_path)) as db:
        rows = db.execute("SELECT key, value FROM app_settings WHERE value LIKE 'enc::%'").fetchall()
        failed = [key for key, value in rows if not is_value_decryptable(value)]
    return not rows or len(failed) < len(rows), failed
