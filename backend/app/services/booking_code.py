import secrets
from sqlalchemy.orm import Session

from app.models.entities import Booking

# Ambiguous characters (0, O, 1, I, L) omitted for readability
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_CODE_PREFIX = "GYM"
_CODE_LENGTH = 6


def generate_unique_booking_code(db: Session, max_attempts: int = 20) -> str:
    for _ in range(max_attempts):
        suffix = "".join(secrets.choice(_ALPHABET) for _ in range(_CODE_LENGTH))
        code = f"{_CODE_PREFIX}-{suffix}"
        exists = db.query(Booking.id).filter(Booking.booking_code == code).first()
        if not exists:
            return code
    raise RuntimeError("Failed to generate a unique booking code. Please retry.")
