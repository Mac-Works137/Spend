from contextlib import closing

import pytest
from werkzeug.security import check_password_hash

from database.db import get_db

VALID = {"name": "Asha Rao", "email": "asha@example.com", "password": "s3cret-pass"}
SUCCESS = b"Account created. Please sign in."
REQUIRED = b"Name, email and password are all required."
BAD_EMAIL = b"Please enter a valid email address."
SHORT_PASSWORD = b"Password must be at least 8 characters."
DUPLICATE = b"An account with this email already exists."


def register(client, **overrides):
    return client.post("/register", data=VALID | overrides)


def get_users():
    with closing(get_db()) as conn:
        return conn.execute("SELECT * FROM users").fetchall()


def test_get_renders_form(client):
    response = client.get("/register")
    assert response.status_code == 200
    for attribute in (
        b'method="POST"', b'action="/register"', b'minlength="8"',
        b'name="name"', b'name="email"', b'name="password"',
    ):
        assert attribute in response.data
    assert b'class="auth-error"' not in response.data


def test_success_redirects_and_shows_message_once(client):
    response = register(client)
    assert response.status_code == 302
    assert response.location == "/login"
    assert SUCCESS in client.get("/login").data
    assert SUCCESS not in client.get("/login").data


def test_stores_normalised_user(client):
    register(client, name="  Asha Rao ", email="  Asha@Example.COM ")
    [user] = get_users()
    assert user["name"] == "Asha Rao"
    assert user["email"] == "asha@example.com"
    assert user["created_at"]


def test_password_is_hashed_and_not_trimmed(client):
    password = "  spaced pass  "
    register(client, password=password)
    [user] = get_users()
    assert password not in user["password_hash"]
    assert check_password_hash(user["password_hash"], password)
    assert not check_password_hash(user["password_hash"], password.strip())


@pytest.mark.parametrize("email", ["asha@example.com", "ASHA@Example.com"])
def test_duplicate_email_is_rejected(client, email):
    register(client)
    response = register(client, name="Someone Else", email=email)
    assert response.status_code == 409
    assert DUPLICATE in response.data
    [user] = get_users()
    assert user["name"] == "Asha Rao"


@pytest.mark.parametrize("field", ["name", "email", "password"])
@pytest.mark.parametrize("value", ["", " " * 10, None])
def test_required_fields(client, field, value):
    # None means the field is missing from the request
    data = {k: v for k, v in (VALID | {field: value}).items() if v is not None}
    response = client.post("/register", data=data)
    assert response.status_code == 400
    assert REQUIRED in response.data
    assert get_users() == []


@pytest.mark.parametrize(
    "email", ["plain", "a@b", "@example.com", "a b@example.com", "a@b@example.com", "a@b..com", "a@b.com."]
)
def test_invalid_email_is_rejected(client, email):
    response = register(client, email=email)
    assert response.status_code == 400
    assert BAD_EMAIL in response.data
    assert get_users() == []


def test_password_minimum_length(client):
    response = register(client, password="1234567")
    assert response.status_code == 400
    assert SHORT_PASSWORD in response.data
    assert get_users() == []

    assert register(client, password="12345678").status_code == 302
    assert len(get_users()) == 1


def test_form_is_refilled_without_password(client):
    invalid = register(client, password="zq7xk")
    register(client)
    duplicate = register(client, password="zq7xk-long-enough")

    assert (invalid.status_code, duplicate.status_code) == (400, 409)
    for response in (invalid, duplicate):
        assert b'value="Asha Rao"' in response.data
        assert b'value="asha@example.com"' in response.data
        assert b"zq7xk" not in response.data
