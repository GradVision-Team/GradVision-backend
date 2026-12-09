"""Password reset: reset token storage, forgot-password and reset-password."""

import hashlib
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.security import verify_password
from app.crud.password_reset import (
    create_reset_token,
    get_usable_reset_token,
    reset_password,
)
from app.models.models import PasswordResetToken, RefreshToken
from app.models.models import User as UserModel


def as_utc(value: datetime) -> datetime:
    """SQLite hands back naive datetimes; they are stored as UTC."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def minutes_ago(minutes: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(minutes=minutes)


def forgot(client, email):
    return client.post("/api/auth/forgot-password", json={"email": email})


def token_from(email) -> str:
    """The raw token from the reset link in a sent email."""
    return re.search(r"reset-password\?token=([\w-]+)", email.text).group(1)


def token_rows(db_session) -> list[PasswordResetToken]:
    db_session.expire_all()
    return list(
        db_session.execute(
            select(PasswordResetToken).order_by(PasswordResetToken.reset_token_id)
        ).scalars()
    )


class TestResetTokenStore:
    def test_raw_token_is_never_stored(self, db_session, user):
        raw = create_reset_token(db_session, user.user_id)

        [row] = token_rows(db_session)
        assert row.token_hash == hashlib.sha256(raw.encode()).hexdigest()
        assert raw not in row.token_hash
        lifetime = as_utc(row.expires_at) - datetime.now(timezone.utc)
        assert abs(lifetime - timedelta(minutes=60)) < timedelta(seconds=5)

    def test_fresh_token_is_usable(self, db_session, user):
        raw = create_reset_token(db_session, user.user_id)

        assert get_usable_reset_token(db_session, raw) is not None

    def test_unknown_token_is_not_usable(self, db_session, user):
        create_reset_token(db_session, user.user_id)

        assert get_usable_reset_token(db_session, "nope") is None

    def test_expired_token_is_not_usable(self, db_session, user):
        raw = create_reset_token(db_session, user.user_id)
        [row] = token_rows(db_session)
        row.expires_at = minutes_ago(1)
        db_session.commit()

        assert get_usable_reset_token(db_session, raw) is None

    def test_second_request_within_a_minute_returns_none(self, db_session, user):
        create_reset_token(db_session, user.user_id)

        assert create_reset_token(db_session, user.user_id) is None
        assert len(token_rows(db_session)) == 1

    def test_new_token_cancels_older_ones(self, db_session, user):
        first = create_reset_token(db_session, user.user_id)
        [row] = token_rows(db_session)
        row.created_at = minutes_ago(2)
        db_session.commit()

        second = create_reset_token(db_session, user.user_id)

        assert second is not None
        assert get_usable_reset_token(db_session, first) is None
        assert get_usable_reset_token(db_session, second) is not None

    def test_reset_password_applies_everything(self, db_session, user):
        raw = create_reset_token(db_session, user.user_id)
        token = get_usable_reset_token(db_session, raw)

        assert reset_password(db_session, token, "New-password1!") is True

        db_session.expire_all()
        stored_user = db_session.get(UserModel, user.user_id)
        assert verify_password("New-password1!", stored_user.hashed_password)
        assert token_rows(db_session)[0].used_at is not None
        sessions = db_session.execute(
            select(RefreshToken).where(RefreshToken.user_id == user.user_id)
        ).scalars()
        revoked = [session.revoked_at is not None for session in sessions]
        assert revoked and all(revoked)  # the fixture's login made one session

    def test_token_cannot_be_used_twice(self, db_session, user):
        raw = create_reset_token(db_session, user.user_id)
        token = get_usable_reset_token(db_session, raw)
        reset_password(db_session, token, "New-password1!")

        assert reset_password(db_session, token, "Other-password2!") is False


class TestForgotPassword:
    def test_known_email_gets_one_reset_link(self, client, user, outbox, monkeypatch):
        monkeypatch.delenv("FRONTEND_URL", raising=False)

        response = forgot(client, user.email)

        assert response.status_code == 200
        assert response.json() == {"success": True}
        [email] = outbox
        assert email.to == user.email
        assert email.subject == "Reset your GradVision password"
        for body in (email.html, email.text):
            assert "http://localhost:3000/reset-password?token=" in body
        assert "60 minutes" in email.text

    def test_unknown_email_gets_the_same_response_and_no_email(
        self, client, user, outbox
    ):
        known = forgot(client, user.email)
        unknown = forgot(client, "nobody@example.com")

        assert unknown.status_code == known.status_code
        assert unknown.json() == known.json()
        assert [email.to for email in outbox] == [user.email]

    def test_differently_cased_email_still_returns_success(self, client, user, outbox):
        response = forgot(client, user.email.upper())

        assert response.status_code == 200
        assert response.json() == {"success": True}
        assert outbox == []

    def test_second_request_within_a_minute_sends_nothing(self, client, user, outbox):
        first = forgot(client, user.email)
        second = forgot(client, user.email)

        assert (first.status_code, second.status_code) == (200, 200)
        assert len(outbox) == 1

    def test_invalid_email_is_rejected(self, client):
        assert forgot(client, "not-an-email").status_code == 422
