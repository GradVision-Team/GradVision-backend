"""
Send the welcome email to one address, to check the email settings by hand.

Run from the repo root:

    uv run python scripts/send_test_email.py you@example.com                   # prints it
    uv run --env-file .env python scripts/send_test_email.py you@example.com   # uses .env

Exits with status 1 if the email could not be sent.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.services.email import frontend_url, render_email, send_email  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Send a test email.")
    parser.add_argument("to", help="address to send to")
    args = parser.parse_args()

    html, text = render_email(
        "welcome", first_name="there", login_url=frontend_url("login")
    )
    if not send_email(args.to, "GradVision test email", html, text):
        return 1
    print("Email handed off without errors.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
