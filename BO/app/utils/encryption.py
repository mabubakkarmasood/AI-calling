"""Utility for encrypting/decrypting sensitive data like Google OAuth tokens."""
import json
from cryptography.fernet import Fernet
from app.config import get_settings

settings = get_settings()


def get_cipher():
    """Get Fernet cipher instance."""
    key = settings.ENCRYPTION_KEY.encode()
    # Pad or derive key if needed - in production use a proper Fernet key
    if len(key) < 32:
        key = key.ljust(32, b"0")
    # Generate a proper Fernet key from the configured key
    import base64
    import hashlib
    derived = hashlib.sha256(key).digest()
    fernet_key = base64.urlsafe_b64encode(derived)
    return Fernet(fernet_key)


def encrypt_data(data: dict) -> str:
    """Encrypt a dictionary to a string."""
    cipher = get_cipher()
    json_bytes = json.dumps(data).encode()
    return cipher.encrypt(json_bytes).decode()


def decrypt_data(encrypted: str) -> dict:
    """Decrypt a string back to a dictionary."""
    cipher = get_cipher()
    decrypted = cipher.decrypt(encrypted.encode())
    return json.loads(decrypted.decode())
