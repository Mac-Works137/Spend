import re
from contextlib import closing
from pathlib import Path

import pytest

from app import build_categories, build_stats, build_transactions, format_date, get_initials
from database.db import create_user, get_db, get_user_by_email, seed_db

SIGN_OUT_LINK = '<a href="/logout" class="nav-cta">Sign out</a>'
EMPTY_MESSAGE = '<p class="profile-empty">No expenses yet.</p>'


def sign_in(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


def execute(sql, params):
    with closing(get_db()) as conn, conn:
        conn.execute(sql, params)


def add_expense(user_id, amount=100.0, category="Food", date="2026-11-08", description="Lunch"):
    execute(
        "INSERT INTO expenses (user_id, amount, category, date, description) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, amount, category, date, description),
    )


def add_twelve_expenses(user_id):
    """Add expenses of 1 to 12 rupees, dated 1 to 12 November."""
    for day in range(1, 13):
        add_expense(user_id, amount=day, date=f"2026-11-{day:02}", description=f"Item {day}")


@pytest.fixture
def user_id(app):
    return create_user("Asha Rao", "asha@example.com", "password123")


@pytest.fixture
def signed_in(client, user_id):
    sign_in(client, user_id)
    return client


def profile_link(text):
    return f'<a href="/profile" class="nav-profile">{text}</a>'


def stat(value):
    return f'<dd class="profile-stat-value">{value}</dd>'


# --- Access ---

def test_signed_out_visitor_is_redirected(client):
    response = client.get("/profile")
    assert response.status_code == 302
    assert response.location == "/login"


def test_profile_is_protected_again_after_logout(signed_in):
    assert signed_in.get("/profile").status_code == 200
    signed_in.get("/logout")
    assert signed_in.get("/profile").location == "/login"


def test_deleted_user_is_signed_out(signed_in, user_id):
    execute("DELETE FROM users WHERE id = ?", (user_id,))
    assert signed_in.get("/profile").location == "/login"
    with signed_in.session_transaction() as session:
        assert "user_id" not in session
    assert signed_in.get("/login").status_code == 200


# --- Whole page ---

def test_user_card(signed_in, user_id):
    execute("UPDATE users SET created_at = ? WHERE id = ?", ("2026-11-03 10:20:30", user_id))
    html = signed_in.get("/profile").text
    for text in (
        '<h1 class="profile-name">Asha Rao</h1>',
        "asha@example.com",
        'aria-hidden="true">AR</span>',
        "Member since November 2026",
    ):
        assert text in html


def test_password_hash_is_not_shown(signed_in):
    html = signed_in.get("/profile").text
    assert get_user_by_email("asha@example.com")["password_hash"] not in html


@pytest.mark.parametrize("name, initials", [
    ("Demo User", "DU"),
    ("Asha", "A"),
    ("asha k rao", "AR"),
])
def test_initials(name, initials):
    assert get_initials(name) == initials


def test_format_date_has_no_leading_zero():
    assert format_date("2026-11-08") == "8 Nov 2026"


def test_seeded_demo_user(client):
    seed_db()
    sign_in(client, get_user_by_email("demo@spendly.com")["id"])
    html = client.get("/profile").text
    for text in (
        '<h1 class="profile-name">Demo User</h1>',
        stat("₹7,844.50"),
        stat("8"),
        stat("Shopping"),
        "Weekly groceries",
        '<span class="profile-badge cat-food">Food</span>',
        '<td role="cell" class="profile-amount">₹1,275.50</td>',
    ):
        assert text in html
    assert html.count('class="profile-badge cat-') == 8
    assert html.count("<progress") == 7
    assert EMPTY_MESSAGE not in html
    assert "style=" not in html


def test_new_user_sees_empty_page(signed_in):
    html = signed_in.get("/profile").text
    for value in ("₹0.00", "0", "—"):
        assert stat(value) in html
    assert html.count(EMPTY_MESSAGE) == 2
    assert "<table" not in html
    assert "<progress" not in html


def test_users_see_only_their_own_expenses(signed_in, user_id):
    other_id = create_user("Ravi Nair", "ravi@example.com", "password123")
    add_expense(user_id, amount=120.0, category="Food", description="Asha lunch")
    add_expense(other_id, amount=999.0, category="Bills", description="Ravi rent")

    html = signed_in.get("/profile").text
    assert "Asha lunch" in html
    assert stat("₹120.00") in html
    assert stat("1") in html
    assert "Ravi" not in html
    assert "Bills" not in html

    sign_in(signed_in, other_id)
    html = signed_in.get("/profile").text
    assert "Ravi rent" in html
    assert stat("₹999.00") in html
    assert "Asha" not in html


def test_user_input_is_escaped(client):
    user_id = create_user("<script>name</script>", "x@example.com", "password123")
    add_expense(user_id, description="<script>note</script>")
    sign_in(client, user_id)
    html = client.get("/profile").text
    assert "&lt;script&gt;name" in html
    assert "&lt;script&gt;note" in html
    assert "<script>n" not in html


# --- Transaction history ---

def test_transactions_are_the_newest_ten(user_id):
    add_twelve_expenses(user_id)
    rows = build_transactions(user_id)
    assert [row["description"] for row in rows] == [f"Item {n}" for n in range(12, 2, -1)]
    assert rows[0] == {
        "date": "12 Nov 2026", "description": "Item 12", "category": "Food", "amount": 12.0,
    }


def test_transactions_on_the_same_date_show_latest_added_first(user_id):
    add_expense(user_id, description="First")
    add_expense(user_id, description="Second")
    assert [row["description"] for row in build_transactions(user_id)] == ["Second", "First"]


def test_transactions_without_description_show_a_dash(signed_in, user_id):
    add_expense(user_id, description=None)
    html = signed_in.get("/profile").text
    assert '<td role="cell" class="profile-description">—</td>' in html
    assert "None" not in html


# --- Summary stats ---

def test_stats_cover_all_expenses(user_id):
    add_twelve_expenses(user_id)
    stats = build_stats(user_id, [{"name": "Food", "total": 78.0}])
    assert stats == {"total_spent": 78.0, "transaction_count": 12, "top_category": "Food"}


def test_stats_top_category_is_the_first_one(user_id):
    ordered = [{"name": "Bills", "total": 50.0}, {"name": "Food", "total": 20.0}]
    assert build_stats(user_id, ordered)["top_category"] == "Bills"


def test_stats_without_expenses(user_id):
    stats = build_stats(user_id, [])
    assert stats == {"total_spent": 0, "transaction_count": 0, "top_category": "—"}


# --- Category breakdown ---

def test_categories_are_largest_first_with_ties_by_name(user_id):
    add_expense(user_id, amount=300.3, category="Transport")
    # 100.1 + 200.2 is slightly more than 300.3 in floating point.
    add_expense(user_id, amount=100.1, category="Food")
    add_expense(user_id, amount=200.2, category="Food")
    add_expense(user_id, amount=300.3, category="Bills")
    add_expense(user_id, amount=500.0, category="Shopping")
    assert build_categories(user_id) == [
        {"name": "Shopping", "total": 500.0},
        {"name": "Bills", "total": 300.3},
        {"name": "Food", "total": 300.3},
        {"name": "Transport", "total": 300.3},
    ]


def test_categories_add_up_to_total_spent(signed_in, user_id):
    add_expense(user_id, amount=10.1, category="Food")
    add_expense(user_id, amount=20.2, category="Bills")
    assert sum(c["total"] for c in build_categories(user_id)) == pytest.approx(30.3)


# --- Navbar and files ---

def test_navbar_shows_name_on_profile_page_only(signed_in):
    profile = signed_in.get("/profile").text
    landing = signed_in.get("/").text
    assert profile_link("Asha Rao") in profile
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
