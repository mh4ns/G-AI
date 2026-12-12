"""Application-layer AES-256-GCM encryption for CBT journal messages (UC-5.2)."""

from __future__ import annotations

import base64
import hashlib
import logging
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

logger = logging.getLogger(__name__)

_NONCE_LEN = 12
_DEV_KEY_WARNED = False


def _resolve_key() -> bytes:
    global _DEV_KEY_WARNED
    raw = settings.CBT_ENCRYPTION_KEY
    if raw:
        try:
            key = base64.b64decode(raw.strip(), validate=True)
        except Exception as exc:
            raise RuntimeError("CBT_ENCRYPTION_KEY must be valid base64 encoding 32 bytes.") from exc
        if len(key) != 32:
            raise RuntimeError("CBT_ENCRYPTION_KEY must decode to exactly 32 bytes (256-bit AES key).")
        return key

    if settings.ENVIRONMENT == "production":
        raise RuntimeError(
            "CBT_ENCRYPTION_KEY must be configured in production to encrypt CBT messages at rest."
        )

    if not _DEV_KEY_WARNED:
        logger.warning("CBT_ENCRYPTION_KEY is unset; deriving a dev-only key from SECRET_KEY.")
        _DEV_KEY_WARNED = True
    return hashlib.sha256(f"g-ai-cbt-dev:{settings.SECRET_KEY}".encode("utf-8")).digest()


def _aad(user_id: int, session_id: int, key_version: int) -> bytes:
    return f"cbt:u{user_id}:s{session_id}:v{key_version}".encode("utf-8")


def encrypt_cbt_content(plaintext: str, *, user_id: int, session_id: int, key_version: int) -> bytes:
    key = _resolve_key()
    nonce = os.urandom(_NONCE_LEN)
    aad = _aad(user_id, session_id, key_version)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), aad)
    return nonce + ciphertext


def decrypt_cbt_content(blob: bytes, *, user_id: int, session_id: int, key_version: int) -> str:
    if len(blob) <= _NONCE_LEN:
        raise ValueError("Corrupted CBT ciphertext payload.")
    key = _resolve_key()
    nonce = blob[:_NONCE_LEN]
    ciphertext = blob[_NONCE_LEN:]
    aad = _aad(user_id, session_id, key_version)
    plaintext = AESGCM(key).decrypt(nonce, ciphertext, aad)
    return plaintext.decode("utf-8")
