"""Hashing de contrasenas con primitivas incluidas en Python."""

import base64
import hashlib
import hmac
import secrets

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000
SALT_BYTES = 16


def hash_password(password: str) -> str:
    """Genera un hash PBKDF2 con sal aleatoria; nunca persiste texto plano."""
    salt = secrets.token_bytes(SALT_BYTES)
    derived_key = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, ITERATIONS
    )
    salt_text = base64.urlsafe_b64encode(salt).decode("ascii").rstrip("=")
    key_text = base64.urlsafe_b64encode(derived_key).decode("ascii").rstrip("=")
    return f"{ALGORITHM}${ITERATIONS}${salt_text}${key_text}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifica un hash almacenado comparando en tiempo constante."""
    try:
        algorithm, iteration_text, salt_text, expected_text = stored_hash.split("$")
        if algorithm != ALGORITHM:
            return False
        iterations = int(iteration_text)
        if not 100_000 <= iterations <= 2_000_000:
            return False
        salt = _decode_base64(salt_text)
        expected = _decode_base64(expected_text)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, iterations
        )
    except (ValueError, TypeError, UnicodeEncodeError):
        return False
    return hmac.compare_digest(actual, expected)


def _decode_base64(value: str) -> bytes:
    padded = value + "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))

