import pytest
from sqlalchemy import select

from app.models.models import User


INVALID_PASSWORDS = [
    pytest.param(
        "Ab1!xyz",
        "at least 8 characters",
        id="too-short",
    ),
    pytest.param(
        "abcdef1!",
        "uppercase letter",
        id="missing-uppercase",
    ),
    pytest.param(
        "Abcdefg!",
        "number",
        id="missing-number",
    ),
    pytest.param(
        "Abcdefg1",
        "special character",
        id="missing-special-character",
    ),
    pytest.param(
        "Abcdef1 ",
        "special character",
        id="space-is-not-special-character",
    ),
    pytest.param(
        "A1!" + "a" * 70,
        "72 UTF-8 bytes",
        id="over-bcrypt-byte-limit",
    ),
    pytest.param(
        "A1!" + "é" * 35,
        "72 UTF-8 bytes",
        id="unicode-over-bcrypt-byte-limit",
    ),
]

VALID_PASSWORDS = [
    pytest.param("Abcdef1!", id="exactly-eight-characters"),
    pytest.param("Abcdefg1!", id="more-than-eight-characters"),
    pytest.param("ABCDEF1!", id="lowercase-not-required"),
    pytest.param("Abcdef1_", id="underscore-is-special-character"),
    pytest.param("A1!" + "a" * 69, id="exactly-72-bytes"),
]


def signup_payload(password):
    return {
        "first_name": "Password",
        "last_name": "Tester",
        "email": "password-test@example.com",
        "password": password,
    }


@pytest.mark.parametrize("password, expected_error", INVALID_PASSWORDS)
def test_signup_rejects_invalid_password(
    client, db_session, password, expected_error
):
    response = client.post(
        "/api/users",
        json=signup_payload(password),
    )

    assert response.status_code == 422
    assert response.json()["success"] is False
    assert expected_error in response.json()["error"]

    # Invalid signup must not create an account.
    stored_user = db_session.execute(
        select(User).where(User.email == "password-test@example.com")
    ).scalar_one_or_none()

    assert stored_user is None


@pytest.mark.parametrize("password", VALID_PASSWORDS)
def test_signup_accepts_valid_password(client, password):
    response = client.post(
        "/api/users",
        json=signup_payload(password),
    )

    assert response.status_code == 201
    assert response.json()["success"] is True

    login = client.post(
        "/api/auth/login",
        json={
            "email": "password-test@example.com",
            "password": password,
        },
    )

    assert login.status_code == 200


@pytest.mark.parametrize("password, expected_error", INVALID_PASSWORDS)
def test_password_update_rejects_invalid_password(
    client, user, password, expected_error
):
    response = client.patch(
        f"/api/users/{user.user_id}",
        headers=user.headers,
        json={"password": password},
    )

    assert response.status_code == 422
    assert response.json()["success"] is False
    assert expected_error in response.json()["error"]

    # A rejected update must leave the original password working.
    login = client.post(
        "/api/auth/login",
        json={"email": user.email, "password": user.password},
    )

    assert login.status_code == 200


@pytest.mark.parametrize("password", VALID_PASSWORDS)
def test_password_update_accepts_valid_password(client, user, password):
    response = client.patch(
        f"/api/users/{user.user_id}",
        headers=user.headers,
        json={"password": password},
    )

    assert response.status_code == 200

    new_login = client.post(
        "/api/auth/login",
        json={"email": user.email, "password": password},
    )
    old_login = client.post(
        "/api/auth/login",
        json={"email": user.email, "password": user.password},
    )

    assert new_login.status_code == 200
    assert old_login.status_code == 401