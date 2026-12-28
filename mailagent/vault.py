"""Secrets for the online page. They live in private/, which Git ignores, and are never printed.

- page key:  locks the task data. It travels only in the part of the link after '#',
             which browsers never send to the website.
- push key:  proves to Apple and Google that notifications really come from you.
"""
import base64
import json
import os
import secrets
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PRIVATE = Path(__file__).parent.parent / "private"
CLOUD_FILES = ("page.key", "push.key", "phones.json")  # what the alert program needs. Never the Outlook key


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def save(name, text):
    PRIVATE.mkdir(mode=0o700, exist_ok=True)
    path = PRIVATE / name
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(text)


def load(name, make):
    """Read a secret, creating it the first time only."""
    path = PRIVATE / name
    if not path.exists():
        save(name, make())
    return path.read_text().strip()


def page_key():
    return unb64(load("page.key", lambda: b64(secrets.token_bytes(32))))


def lock(data, key):
    """AES-256-GCM: unreadable without the key, and any tampering is detected."""
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(key).encrypt(nonce, json.dumps(data, ensure_ascii=False).encode(), None)


def unlock(data, key):
    return json.loads(AESGCM(key).decrypt(data[:12], data[12:], None))


def push_key():
    def make():
        return b64(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32, "big"))
    return load("push.key", make)


def push_public():
    private = ec.derive_private_key(int.from_bytes(unb64(push_key()), "big"), ec.SECP256R1())
    return b64(private.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))


def phones():
    path = PRIVATE / "phones.json"
    return json.loads(path.read_text()) if path.exists() else {}


def save_phones(value):
    save("phones.json", json.dumps(value, indent=1))
