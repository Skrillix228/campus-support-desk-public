from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError

SESSION_LIFETIME = timedelta(hours=12)
password_hasher = PasswordHasher(type=Type.ID)
_dummy_hash = password_hasher.hash(token_urlsafe(32))


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return password_hasher.verify(password_hash or _dummy_hash, password) and bool(password_hash)
    except InvalidHashError:
        # Rows created before authentication can have a non-Argon2 placeholder.
        try:
            password_hasher.verify(_dummy_hash, password)
        except VerificationError:
            pass
        return False
    except VerificationError:
        return False


def token_digest(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def utc_now() -> datetime:
    # SQLite DateTime columns represent UTC without a timezone offset.
    return datetime.now(UTC).replace(tzinfo=None)
