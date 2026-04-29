"""Encrypted local storage for OAuth token payloads."""

from __future__ import annotations

import json
from pathlib import Path

from cryptography.fernet import Fernet

from mailmind.core.config import APP_DIR

TOKENS_DIR = APP_DIR / "tokens"
KEY_PATH = APP_DIR / ".key"


def _ensure_dirs() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    TOKENS_DIR.mkdir(parents=True, exist_ok=True)


def _token_path(email: str) -> Path:
    safe_email = email.strip().lower().replace("@", "__at__").replace("/", "_")
    return TOKENS_DIR / f"{safe_email}.token"


def token_path_for_email(email: str) -> Path:
    """Expose deterministic token file path for account records."""
    return _token_path(email)


def _load_key() -> bytes:
    _ensure_dirs()
    if KEY_PATH.exists():
        return KEY_PATH.read_bytes()

    key = Fernet.generate_key()
    KEY_PATH.write_bytes(key)
    KEY_PATH.chmod(0o600)
    return key


def _fernet() -> Fernet:
    return Fernet(_load_key())


def save_token(email: str, token_dict: dict) -> None:
    """Encrypt and persist a token payload for one account."""
    _ensure_dirs()
    serialized = json.dumps(token_dict, separators=(",", ":"), sort_keys=True).encode("utf-8")
    encrypted = _fernet().encrypt(serialized)
    _token_path(email).write_bytes(encrypted)


def load_token(email: str) -> dict:
    """Load and decrypt a token payload for one account."""
    token_file = _token_path(email)
    if not token_file.exists():
        raise FileNotFoundError(f"No token found for {email}")

    decrypted = _fernet().decrypt(token_file.read_bytes())
    payload = json.loads(decrypted.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Stored token payload is invalid.")
    return payload


def delete_token(email: str) -> None:
    """Delete encrypted token payload if present."""
    token_file = _token_path(email)
    if token_file.exists():
        token_file.unlink()
