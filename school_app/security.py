"""Password hashing and permission helpers. Passwords are never stored in plain text."""
import hashlib
import hmac
import os
from functools import wraps

_ITERATIONS = 310_000

def hash_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must contain at least 8 characters.")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${salt.hex()}${digest.hex()}"

def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(actual.hex(), digest_hex)
    except (ValueError, TypeError):
        return False

def require_roles(*roles):
    """Guard service/UI functions; always enforce permissions server-side."""
    def decorator(func):
        @wraps(func)
        def wrapped(*args, **kwargs):
            user = kwargs.pop("_current_user", None)
            if not user or user.get("role") not in roles:
                raise PermissionError("Your account does not have permission to perform this action.")
            return func(*args, **kwargs)
        return wrapped
    return decorator

def can_access_school(user: dict, school_id: int) -> bool:
    return bool(user and (user.get("role") == "Platform Super Administrator" or user.get("school_id") == school_id))
