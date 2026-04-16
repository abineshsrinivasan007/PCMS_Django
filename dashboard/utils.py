import base64
import hashlib
from cryptography.fernet import Fernet
from django.conf import settings

def get_cipher():
    # Derive a 32-byte key from Django's SECRET_KEY
    key_base = settings.SECRET_KEY.encode()
    key = base64.urlsafe_b64encode(hashlib.sha256(key_base).digest())
    return Fernet(key)

def encrypt_value(value):
    if not value: return None
    cipher = get_cipher()
    return cipher.encrypt(value.encode()).decode()

def decrypt_value(encrypted_value):
    if not encrypted_value: return None
    try:
        cipher = get_cipher()
        return cipher.decrypt(encrypted_value.encode()).decode()
    except Exception:
        # Fallback if value wasn't encrypted (for existing data)
        return encrypted_value
