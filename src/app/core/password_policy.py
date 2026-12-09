import re
from typing import Annotated

from pydantic import AfterValidator


def validate_password(password: str) -> str:
    errors = []

    if len(password) < 8:
        errors.append("at least 8 characters")

    if not re.search(r"[A-Z]", password):
        errors.append("at least one uppercase letter (A-Z)")

    if not re.search(r"[0-9]", password):
        errors.append("at least one number (0-9)")

    # ASCII punctuation, including ! @ # $ % & * _ and others.
    if not re.search(
        r"[\x21-\x2F\x3A-\x40\x5B-\x60\x7B-\x7E]",
        password,
    ):
        errors.append("at least one special character (such as !, @, #, or _)")

    if errors:
        raise ValueError(
            "Password must contain " + ", ".join(errors) + "."
        )

    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must be 72 UTF-8 bytes or fewer.")

    return password


NewPassword = Annotated[str, AfterValidator(validate_password)]