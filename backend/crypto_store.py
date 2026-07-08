"""Fernet encryption for integration credentials (key from backend/.env)."""
import os

from cryptography.fernet import Fernet


def _fernet() -> Fernet:
    return Fernet(os.environ["INTEGRATION_ENCRYPTION_KEY"].encode())


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def mask_secret(value: str) -> str:
    if not value:
        return ""
    return f"{value[:3]}***{value[-3:]}" if len(value) > 8 else "***"
