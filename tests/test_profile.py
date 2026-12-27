import re
from pathlib import Path

import pytest

SIGN_OUT_LINK = '<a href="/logout" class="nav-cta">Sign out</a>'


@pytest.fixture
def signed_in(client):
    """A signed-in client. The page uses hardcoded data, so no user row is needed."""
    with client.session_transaction() as session:
        session["user_id"] = 1
    return client


def profile_link(text):
    return f'<a href="/profile" class="nav-profile">{text}</a>'


def test_signed_out_visitor_is_redirected(client):
    response = client.get("/profile")
    assert response.status_code == 302
    assert response.location == "/login"


def test_profile_is_protected_again_after_logout(signed_in):
    assert signed_in.get("/profile").status_code == 200
    signed_in.get("/logout")
    assert signed_in.get("/profile").location == "/login"


def test_profile_shows_all_sections(signed_in):
    response = signed_in.get("/profile")
    html = response.text
    assert response.status_code == 200
    for text in (
        '<h1 class="profile-name">Demo User</h1>',
        "demo@spendly.com",
        "Member since November 2026",
        '<dd class="profile-stat-value">₹7,844.50</dd>',
        '<dd class="profile-stat-value">8</dd>',
        '<dd class="profile-stat-value">Shopping</dd>',
        "Weekly groceries",
        '<td role="cell" class="profile-date">28 Nov 2026</td>',
        '<span class="profile-badge cat-food">Food</span>',
        '<td role="cell" class="profile-amount">₹1,275.50</td>',
    ):
        assert text in html
    assert html.count('class="profile-badge cat-') == 8
    assert html.count("<progress") == 7
    assert "style=" not in html


def test_navbar_shows_name_on_profile_page_only(signed_in):
    profile = signed_in.get("/profile").text
    landing = signed_in.get("/").text
    assert profile_link("Demo User") in profile
    assert profile_link("Profile") in landing
    assert SIGN_OUT_LINK in profile
    assert SIGN_OUT_LINK in landing


def test_signed_out_navbar_has_no_profile_link(client):
    assert "nav-profile" not in client.get("/").text


@pytest.mark.parametrize("name", ["templates/profile.html", "static/css/profile.css"])
def test_page_files_have_no_hex_colours_or_style_tags(name):
    source = (Path(__file__).resolve().parent.parent / name).read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", source)
    assert "<style" not in source
