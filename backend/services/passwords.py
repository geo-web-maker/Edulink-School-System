"""
One place to hash/verify passwords, so no router ever imports passlib
directly. bcrypt via passlib -- deliberately not rolling anything
custom here.
"""
import secrets
import string

from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

_TEMP_PW_ALPHABET = string.ascii_letters + string.digits


def generate_temp_password(length: int = 10) -> str:
    """Guide-driven: admin no longer chooses a teacher's password (that
    defeated the point of verifying it). This generates a one-time temp
    password, sent by SMS, that the teacher must replace before they can
    use the account (see Teacher.must_change_password)."""
    return "".join(secrets.choice(_TEMP_PW_ALPHABET) for _ in range(length))


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    if not hashed:
        return False
    try:
        return pwd_context.verify(plain, hashed)
    except ValueError:
        return False
