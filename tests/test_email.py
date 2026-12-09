"""Tests for the email service. Nothing here touches the network."""

import json
import logging

import httpx
import pytest
from jinja2 import UndefinedError

from app.services import email as email_service
from app.services.email import (
    BrevoEmailSender,
    ConsoleEmailSender,
    frontend_url,
    get_email_sender,
    render_email,
    send_email,
)

API_KEY = "test-brevo-key"
MESSAGE = {
    "to": "ada@example.com",
    "subject": "Hello Ada",
    "html": "<p>secret-html-body</p>",
    "text": "secret-text-body",
}


@pytest.fixture(autouse=True)
def clean_email_env(monkeypatch):
    """Start from no email settings, whatever the developer's shell exports."""
    for name in ("EMAIL_BACKEND", "BREVO_API_KEY", "EMAIL_FROM", "FRONTEND_URL"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def brevo_env(monkeypatch):
    monkeypatch.setenv("EMAIL_BACKEND", "brevo")
    monkeypatch.setenv("BREVO_API_KEY", API_KEY)
    monkeypatch.setenv("EMAIL_FROM", "GradVision <hello@example.com>")


@pytest.fixture
def mock_brevo(monkeypatch):
    """Answer httpx.post with `handler`, via a real httpx client but no network."""

    def _mock_brevo(handler):
        def post(url, **kwargs):
            with httpx.Client(transport=httpx.MockTransport(handler)) as client:
                return client.post(url, **kwargs)

        monkeypatch.setattr(httpx, "post", post)

    return _mock_brevo


class TestGetEmailSender:
    @pytest.mark.parametrize("value", [None, "", "  ", "console"])
    def test_console_is_the_default(self, monkeypatch, value):
        if value is not None:
            monkeypatch.setenv("EMAIL_BACKEND", value)

        assert isinstance(get_email_sender(), ConsoleEmailSender)

    def test_brevo(self, brevo_env):
        assert isinstance(get_email_sender(), BrevoEmailSender)

    def test_backend_name_ignores_case(self, monkeypatch, brevo_env):
        monkeypatch.setenv("EMAIL_BACKEND", "Brevo")

        assert isinstance(get_email_sender(), BrevoEmailSender)

    def test_unknown_backend_is_rejected(self, monkeypatch):
        monkeypatch.setenv("EMAIL_BACKEND", "pigeon")

        with pytest.raises(ValueError, match="EMAIL_BACKEND"):
            get_email_sender()

    @pytest.mark.parametrize("name", ["BREVO_API_KEY", "EMAIL_FROM"])
    def test_brevo_requires_its_settings(self, monkeypatch, brevo_env, name):
        monkeypatch.setenv(name, " ")

        with pytest.raises(ValueError, match=name):
            get_email_sender()

    def test_sender_must_be_an_email_address(self, monkeypatch, brevo_env):
        monkeypatch.setenv("EMAIL_FROM", "GradVision")

        with pytest.raises(ValueError, match="EMAIL_FROM"):
            get_email_sender()


class TestConsole:
    def test_prints_the_email(self, capsys):
        assert send_email(**MESSAGE) is True

        printed = capsys.readouterr().out
        assert "ada@example.com" in printed
        assert "Hello Ada" in printed
        assert "secret-text-body" in printed


class TestBrevo:
    def test_request(self, brevo_env, mock_brevo):
        requests = []

        def accept(request):
            requests.append(request)
            return httpx.Response(201, json={"messageId": "<1@example.com>"})

        mock_brevo(accept)

        assert send_email(**MESSAGE) is True

        [request] = requests
        assert request.method == "POST"
        assert str(request.url) == "https://api.brevo.com/v3/smtp/email"
        assert request.headers["api-key"] == API_KEY
        assert json.loads(request.content) == {
            "sender": {"email": "hello@example.com", "name": "GradVision"},
            "to": [{"email": "ada@example.com"}],
            "subject": "Hello Ada",
            "htmlContent": "<p>secret-html-body</p>",
            "textContent": "secret-text-body",
        }

    def test_sender_without_a_display_name(self, monkeypatch, brevo_env, mock_brevo):
        monkeypatch.setenv("EMAIL_FROM", "hello@example.com")
        senders = []

        def accept(request):
            senders.append(json.loads(request.content)["sender"])
            return httpx.Response(201, json={"messageId": "<1@example.com>"})

        mock_brevo(accept)

        assert send_email(**MESSAGE) is True
        assert senders == [{"email": "hello@example.com"}]


def reject(request):
    return httpx.Response(
        400, json={"code": "invalid_parameter", "message": "sender not valid"}
    )


def time_out(request):
    raise httpx.ConnectTimeout("timed out", request=request)


class TestFailures:
    @pytest.mark.parametrize("handler", [reject, time_out])
    def test_is_logged_and_does_not_raise(self, brevo_env, mock_brevo, caplog, handler):
        mock_brevo(handler)

        assert send_email(**MESSAGE) is False

        [record] = caplog.records
        assert record.levelno == logging.ERROR
        assert "Hello Ada" in caplog.text

    def test_log_says_why_brevo_refused(self, brevo_env, mock_brevo, caplog):
        mock_brevo(reject)

        send_email(**MESSAGE)

        assert "400" in caplog.text
        assert "sender not valid" in caplog.text

    @pytest.mark.parametrize("handler", [reject, time_out])
    def test_log_leaks_neither_key_nor_body(
        self, brevo_env, mock_brevo, caplog, handler
    ):
        caplog.set_level(logging.DEBUG)
        mock_brevo(handler)

        send_email(**MESSAGE)

        assert caplog.text
        assert API_KEY not in caplog.text
        assert "secret-html-body" not in caplog.text
        assert "secret-text-body" not in caplog.text

    def test_bad_settings_do_not_raise(self, monkeypatch, caplog):
        monkeypatch.setenv("EMAIL_BACKEND", "pigeon")

        assert send_email(**MESSAGE) is False
        assert "EMAIL_BACKEND" in caplog.text


class TestTemplates:
    def test_welcome(self):
        bodies = render_email(
            "welcome", first_name="Ada", login_url="https://example.com/login"
        )

        for body in bodies:
            assert "Ada" in body
            assert "https://example.com/login" in body

    def test_password_reset(self):
        url = "https://example.com/reset-password?token=abc123"
        bodies = render_email("password_reset", reset_url=url, expires_minutes=60)

        for body in bodies:
            assert url in body
            assert "60 minutes" in body

    def test_html_escapes_user_input(self):
        html, text = render_email(
            "welcome", first_name="<script>x</script>", login_url="https://example.com"
        )

        assert "<script>" not in html
        assert "&lt;script&gt;" in html
        assert "<script>x</script>" in text  # plain text needs no escaping

    def test_missing_value_is_an_error_not_a_blank(self):
        with pytest.raises(UndefinedError):
            render_email("welcome", login_url="https://example.com")


class TestSendWelcomeEmail:
    def test_template_error_is_logged_not_raised(self, monkeypatch, caplog):
        def broken_render(template, **context):
            raise RuntimeError("template missing")

        monkeypatch.setattr(email_service, "render_email", broken_render)

        assert email_service.send_welcome_email("ada@example.com", "Ada") is False
        assert "welcome" in caplog.text


class TestFrontendUrl:
    @pytest.mark.parametrize("value", [None, "", " "])
    def test_defaults_to_the_local_frontend(self, monkeypatch, value):
        if value is not None:
            monkeypatch.setenv("FRONTEND_URL", value)

        assert frontend_url() == "http://localhost:3000"

    @pytest.mark.parametrize("base", ["https://example.com", "https://example.com/"])
    @pytest.mark.parametrize("path", ["login", "/login"])
    def test_joins_with_one_slash(self, monkeypatch, base, path):
        monkeypatch.setenv("FRONTEND_URL", base)

        assert frontend_url(path) == "https://example.com/login"


class TestOutbox:
    def test_records_instead_of_sending(self, outbox):
        # Looked up on the module, the way a route would call it.
        assert email_service.send_email(**MESSAGE) is True

        [email] = outbox
        assert (email.to, email.subject) == ("ada@example.com", "Hello Ada")
        assert email.html == "<p>secret-html-body</p>"
        assert email.text == "secret-text-body"


class TestSendPasswordResetEmail:
    def test_template_error_is_logged_not_raised(self, monkeypatch, caplog):
        def broken_render(template, **context):
            raise RuntimeError("template missing")

        monkeypatch.setattr(email_service, "render_email", broken_render)

        sent = email_service.send_password_reset_email(
            "ada@example.com", "https://example.com/reset-password?token=abc", 60
        )

        assert sent is False
        assert "password reset" in caplog.text
