import re
from contextlib import closing
from pathlib import Path

import pytest

from database.db import create_user, get_db

ACTIVE_LINK = '<a href="/analytics" class="nav-analytics" aria-current="page">Analytics</a>'
INACTIVE_LINK = '<a href="/analytics" class="nav-analytics">Analytics</a>'


@pytest.fixture
def user_id(app):
    return create_user("Asha Rao", "asha@example.com", "password123")


@pytest.fixture
def signed_in(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id
    return client


# --- Access ---

def test_signed_out_visitor_is_redirected(client):
    response = client.get("/analytics")
    assert response.status_code == 302
    assert response.location == "/login"


def test_signed_in_user_sees_coming_soon_page(signed_in):
    response = signed_in.get("/analytics")
    assert response.status_code == 200
    assert "Coming soon" in response.text
    assert "Advanced Analytics</h1>" in response.text
    assert "css/analytics.css" in response.text


def test_analytics_is_protected_again_after_logout(signed_in):
    signed_in.get("/logout")
    assert signed_in.get("/analytics").location == "/login"


def test_deleted_user_is_signed_out(signed_in, user_id):
    with closing(get_db()) as conn, conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    assert signed_in.get("/analytics").location == "/login"
    with signed_in.session_transaction() as session:
        assert "user_id" not in session


# --- Navbar ---

def test_link_is_active_on_analytics_page(signed_in):
    assert ACTIVE_LINK in signed_in.get("/analytics").text


@pytest.mark.parametrize("path", ["/", "/profile", "/terms"])
def test_link_is_inactive_on_other_pages(signed_in, path):
    page = signed_in.get(path).text
    assert INACTIVE_LINK in page
    assert "aria-current" not in page


@pytest.mark.parametrize("path", ["/", "/login", "/register", "/terms"])
def test_signed_out_navbar_has_no_analytics_link(client, path):
    assert "nav-analytics" not in client.get(path).text


# --- Files ---

@pytest.mark.parametrize("name", ["templates/analytics.html", "static/css/analytics.css"])
def test_page_files_have_no_hex_colours_or_inline_styles(name):
    source = (Path(__file__).resolve().parent.parent / name).read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", source)
    assert "<style" not in source
    assert "style=" not in source
