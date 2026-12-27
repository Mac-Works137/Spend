from contextlib import closing

import pytest

from database.db import create_user, get_db, seed_db

EMAIL = "asha@example.com"
PASSWORD = "s3cret-pass"
REQUIRED = b"Email and password are required."
INCORRECT = b"Incorrect email or password."
SIGNED_OUT = b"You have been signed out."


@pytest.fixture
def user_id(app):
    return create_user("Asha Rao", EMAIL, PASSWORD)


@pytest.fixture
def signed_in(client, user_id):
    """A client that is already signed in."""
    assert login(client).status_code == 302
    return client


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/login", data={"email": email, "password": password})


def session_data(client):
    with client.session_transaction() as session:
        return dict(session)


def assert_signed_in_navbar(html):
    assert b'<a href="/logout" class="nav-cta">Sign out</a>' in html
    assert b'<a href="/login">Sign in</a>' not in html
    assert b"Get started" not in html


def assert_signed_out_navbar(html):
    assert b"Sign out" not in html
    assert b'<a href="/login">Sign in</a>' in html
    assert b'<a href="/register" class="nav-cta">Get started</a>' in html


def test_demo_user_can_sign_in(client):
    seed_db()
    response = login(client, "demo@spendly.com", "demo123")
    assert response.status_code == 302
    assert response.location == "/profile"
    assert "user_id" in session_data(client)


def test_login_replaces_session_with_only_the_user_id(client, user_id):
    with client.session_transaction() as session:
        session["leftover"] = "old"
    response = login(client)
    assert session_data(client) == {"user_id": user_id}
    assert "SameSite=Lax" in response.headers["Set-Cookie"]


def test_registered_user_signs_in_with_exact_password(client):
    password = "  spaced pass  "
    client.post("/register", data={"name": "Ravi", "email": "ravi@example.com", "password": password})
    assert login(client, "ravi@example.com", password.strip()).status_code == 401
    assert login(client, "ravi@example.com", password).status_code == 302


@pytest.mark.parametrize("email", ["ASHA@Example.com", "  asha@example.com  "])
def test_email_is_normalised(client, user_id, email):
    assert login(client, email=email).status_code == 302
    assert session_data(client) == {"user_id": user_id}


@pytest.mark.parametrize(
    "email, password", [(EMAIL, "wrong-password"), ("nobody@example.com", PASSWORD)]
)
def test_wrong_credentials_are_rejected(client, user_id, email, password):
    response = login(client, email, password)
    assert response.status_code == 401
    assert INCORRECT in response.data
    assert "user_id" not in session_data(client)


@pytest.mark.parametrize("field", ["email", "password"])
@pytest.mark.parametrize("value", ["", "   ", None])
def test_required_fields(client, user_id, field, value):
    # None means the field is missing from the request
    fields = {"email": EMAIL, "password": PASSWORD, field: value}
    response = client.post("/login", data={k: v for k, v in fields.items() if v is not None})
    assert response.status_code == 400
    assert REQUIRED in response.data
    assert "user_id" not in session_data(client)


def test_form_is_refilled_without_password(client, user_id):
    incorrect = login(client, password="zq7xk-wrong")
    blank_email = login(client, email="", password="zq7xk-wrong")
    blank_password = login(client, password="")

    assert [r.status_code for r in (incorrect, blank_email, blank_password)] == [401, 400, 400]
    for response in (incorrect, blank_password):
        assert b'value="asha@example.com"' in response.data
    for response in (incorrect, blank_email):
        assert b"zq7xk" not in response.data


def test_signed_out_pages(client):
    html = client.get("/").data
    assert_signed_out_navbar(html)
    assert html.count(b"Create free account") == 2


def test_signed_in_pages(signed_in):
    # Visiting several pages also shows that the session persists
    for path in ("/", "/terms", "/privacy", "/"):
        assert_signed_in_navbar(signed_in.get(path).data)
    html = signed_in.get("/").data
    assert b"Create free account" not in html
    assert b"Ready to take control?" not in html
    assert b'id="how-it-works-btn"' in html


def test_logout_ends_session_and_shows_message_once(signed_in):
    response = signed_in.get("/logout")
    assert response.status_code == 302
    assert response.location == "/login"
    assert "user_id" not in session_data(signed_in)

    html = signed_in.get("/login").data
    assert SIGNED_OUT in html
    assert_signed_out_navbar(html)
    assert SIGNED_OUT not in signed_in.get("/login").data


def test_logout_when_already_signed_out(client):
    response = client.get("/logout")
    assert response.status_code == 302
    assert response.location == "/login"
    assert SIGNED_OUT in client.get("/login").data


@pytest.mark.parametrize("path", ["/login", "/register"])
def test_signed_in_user_is_redirected_from_auth_pages(signed_in, user_id, path):
    new_user = {"name": "Ravi", "email": "ravi@example.com", "password": "another-pass"}
    for response in (signed_in.get(path), signed_in.post(path, data=new_user)):
        assert response.status_code == 302
        assert response.location == "/profile"
    assert session_data(signed_in) == {"user_id": user_id}
    with closing(get_db()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
