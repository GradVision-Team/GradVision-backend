"""Outgoing email.

Routes call `send_email`, which never raises, so a mail problem can't break a request.
Where the mail goes depends on EMAIL_BACKEND: "console" (the default) prints it, and
"brevo" sends it for real. Settings are read on each send; see .env.example.
"""

import logging
import os
from email.utils import parseaddr
from typing import Protocol

import httpx
from jinja2 import Environment, PackageLoader, StrictUndefined, select_autoescape

logger = logging.getLogger(__name__)

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
DEFAULT_FRONTEND_URL = "http://localhost:3000"

_templates = Environment(
    loader=PackageLoader("app", "templates/email"),
    autoescape=select_autoescape(),  # escapes .html templates, not .txt
    undefined=StrictUndefined,
)


class EmailError(Exception):
    """The provider refused to send an email."""


class EmailSender(Protocol):
    def send(self, to: str, subject: str, html: str, text: str) -> None:
        """Send one email, raising an exception if it can't be sent."""
        ...


class ConsoleEmailSender:
    """Prints emails instead of sending them, for local development and tests."""

    def send(self, to: str, subject: str, html: str, text: str) -> None:
        print(
            f"--- Email to {to}: {subject} ---\n{text}\n--- End email ---", flush=True
        )


class BrevoEmailSender:
    """Sends emails through Brevo's HTTP API."""

    def __init__(self, api_key: str, from_address: str) -> None:
        name, address = parseaddr(from_address)
        if "@" not in address:
            raise ValueError(
                "EMAIL_FROM must be an address like 'GradVision <hello@example.com>'"
            )
        self._api_key = api_key
        self._sender = {"email": address}
        if name:
            self._sender["name"] = name

    def send(self, to: str, subject: str, html: str, text: str) -> None:
        response = httpx.post(
            BREVO_URL,
            headers={"api-key": self._api_key},
            json={
                "sender": self._sender,
                "to": [{"email": to}],
                "subject": subject,
                "htmlContent": html,
                "textContent": text,
            },
            timeout=10,
        )
        if not response.is_success:
            raise EmailError(
                f"Brevo returned {response.status_code}: {response.text[:500]}"
            )


def _setting(name: str, default: str = "") -> str:
    """Read an env var, treating a blank value as unset."""
    return os.getenv(name, "").strip() or default


def _required_setting(name: str) -> str:
    value = _setting(name)
    if not value:
        raise ValueError(f"{name} must be set when EMAIL_BACKEND is 'brevo'")
    return value


def get_email_sender() -> EmailSender:
    backend = _setting("EMAIL_BACKEND", "console").lower()
    if backend == "console":
        return ConsoleEmailSender()
    if backend == "brevo":
        return BrevoEmailSender(
            api_key=_required_setting("BREVO_API_KEY"),
            from_address=_required_setting("EMAIL_FROM"),
        )
    raise ValueError(f"EMAIL_BACKEND must be 'console' or 'brevo', not {backend!r}")


def send_email(to: str, subject: str, html: str, text: str) -> bool:
    """Send an email and return whether it worked. Failures are logged, never raised."""
    try:
        get_email_sender().send(to, subject, html, text)
    except Exception:
        # Leave the body out of the log: it can hold a password reset link.
        logger.exception("Could not send email %r", subject)
        return False
    return True


def render_email(template: str, **context: object) -> tuple[str, str]:
    """Render templates/email/<template>.html and .txt, returning (html, text)."""
    html = _templates.get_template(f"{template}.html").render(context)
    text = _templates.get_template(f"{template}.txt").render(context)
    return html, text


def send_welcome_email(to: str, first_name: str) -> bool:
    """Send the welcome email for a new account. Never raises, like send_email."""
    try:
        html, text = render_email(
            "welcome", first_name=first_name, login_url=frontend_url("login")
        )
    except Exception:
        logger.exception("Could not render the welcome email")
        return False
    return send_email(to, "Welcome to GradVision", html, text)


def frontend_url(path: str = "") -> str:
    """Build a link to a frontend page, for use in emails."""
    base = _setting("FRONTEND_URL", DEFAULT_FRONTEND_URL).rstrip("/")
    return f"{base}/{path.lstrip('/')}" if path else base


def send_password_reset_email(to: str, reset_url: str, expires_minutes: int) -> bool:
    """Send a password reset link. Never raises, like send_email."""
    try:
        html, text = render_email(
            "password_reset", reset_url=reset_url, expires_minutes=expires_minutes
        )
    except Exception:
        logger.exception("Could not render the password reset email")
        return False
    return send_email(to, "Reset your GradVision password", html, text)
