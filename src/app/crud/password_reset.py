"""Database operations for password reset tokens."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..core.security import generate_reset_token, hash_password, hash_token
from ..models.models import PasswordResetToken
from .auth import revoke_all_refresh_tokens
from .user import get_user_by_id

RESET_TOKEN_EXPIRE_MINUTES = 60
# Don't send another email if the last one went out this recently.
RESET_REQUEST_COOLDOWN = timedelta(seconds=60)


def _as_utc(value: datetime) -> datetime:
    # SQLite returns naive datetimes; everything here is stored as UTC.
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def create_reset_token(db: Session, user_id: int) -> str | None:
    """Create a reset token and return the raw token, which is not stored.

    Older unused tokens stop working. Returns None, without creating anything,
    if the user's last token is less than RESET_REQUEST_COOLDOWN old.
    """
    now = datetime.now(timezone.utc)
    unused = db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user_id,
            PasswordResetToken.used_at.is_(None),
        )
    ).scalars()
    unused = list(unused)

    if any(
        now - _as_utc(token.created_at) < RESET_REQUEST_COOLDOWN for token in unused
    ):
        return None

    for token in unused:
        token.used_at = now

    raw_token = generate_reset_token()
    db.add(
        PasswordResetToken(
            user_id=user_id,
            token_hash=hash_token(raw_token),
            created_at=now,
            expires_at=now + timedelta(minutes=RESET_TOKEN_EXPIRE_MINUTES),
        )
    )
    db.commit()
    return raw_token


def get_usable_reset_token(db: Session, raw_token: str) -> PasswordResetToken | None:
    """Return the token if it exists, is unused and hasn't expired."""
    try:
        token_hash = hash_token(raw_token)
    except UnicodeEncodeError:  # e.g. a lone surrogate from JSON: can't be ours
        return None
    token = db.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    ).scalar_one_or_none()

    if token is None or token.used_at is not None:
        return None
    if _as_utc(token.expires_at) <= datetime.now(timezone.utc):
        return None
    return token


def reset_password(
    db: Session, reset_token: PasswordResetToken, new_password: str
) -> bool:
    """Use the token to set a new password and log the user out everywhere.

    Returns False if the token was already used (for example by a request that
    got there first) or its user no longer exists.
    """
    # Claim the token in one statement, so two requests can't both use it.
    claimed = db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.reset_token_id == reset_token.reset_token_id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=datetime.now(timezone.utc))
    )
    user = get_user_by_id(db, reset_token.user_id)
    if claimed.rowcount != 1 or user is None:
        db.rollback()
        return False

    user.hashed_password = hash_password(new_password)
    revoke_all_refresh_tokens(db, user.user_id)
    db.commit()
    return True
