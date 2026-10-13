"""Password hashing and verification helpers for AirMes."""

import hashlib
import hmac
import secrets


PASSWORD_HASH_NAME = "pbkdf2_sha256"
PASSWORD_HASH_ITERATIONS = 600_000
PASSWORD_SALT_SIZE = 16
PASSWORD_HASH_SIZE = 32


def hash_password(password: str) -> str:
    """Return a salted PBKDF2-SHA256 representation of a password."""
    salt = secrets.token_bytes(PASSWORD_SALT_SIZE)
    derived_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_HASH_ITERATIONS,
    )

    return "$".join(
        [
            PASSWORD_HASH_NAME,
            str(PASSWORD_HASH_ITERATIONS),
            salt.hex(),
            derived_hash.hex(),
        ]
    )


def verify_password(password: str, stored_password_hash: str) -> bool:
    """Return whether a password matches a valid stored password hash."""
    if not isinstance(stored_password_hash, str):
        return False

    hash_parts = stored_password_hash.split("$")
    if len(hash_parts) != 4:
        return False

    hash_name, iteration_text, salt_text, expected_hash_text = hash_parts

    try:
        iteration_count = int(iteration_text)
        salt = bytes.fromhex(salt_text)
        expected_hash = bytes.fromhex(expected_hash_text)
    except ValueError:
        return False

    if hash_name != PASSWORD_HASH_NAME:
        return False
    if iteration_count != PASSWORD_HASH_ITERATIONS:
        return False
    if len(salt) != PASSWORD_SALT_SIZE:
        return False
    if len(expected_hash) != PASSWORD_HASH_SIZE:
        return False

    derived_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iteration_count,
    )
    return hmac.compare_digest(derived_hash, expected_hash)
