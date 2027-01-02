import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

import pytest

from database import db
from database.db import CATEGORIES, create_expense, create_user, get_db

REQUIRED_ERROR = "Amount, category and date are required."
AMOUNT_ERROR = (
    "Please enter an amount between 0.01 and 9,999,999.99, with up to 2 decimal places."
)
CATEGORY_ERROR = "Please choose a category from the list."
DATE_ERROR = "Please enter a valid date."
DESCRIPTION_ERROR = "Description must be 200 characters or fewer."
SUCCESS = "Expense added."

VALID = {
    "amount": "250.50",
    "category": "Food",
    "date": "2026-11-08",
    "description": "Team lunch",
}


def sign_in(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


def submit(client, **changes):
    """Post the valid form with some fields changed. None leaves a field out."""
    data = {name: value for name, value in (VALID | changes).items() if value is not None}
    return client.post("/expenses/add", data=data)


def saved_expenses():
    with closing(get_db()) as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM expenses ORDER BY id")]


def delete_user(user_id):
    with closing(get_db()) as conn, conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


def assert_rejected(response, error):
    assert response.status_code == 400
    assert f'<p class="auth-error" role="alert">{error}</p>' in response.text
    assert response.text.count('role="alert"') == 1
    assert saved_expenses() == []


@pytest.fixture
def user_id(app):
    return create_user("Asha Rao", "asha@example.com", "password123")


@pytest.fixture
def signed_in(client, user_id):
    sign_in(client, user_id)
    return client


# --- Access ---

@pytest.mark.parametrize("method", ["get", "post"])
def test_signed_out_visitor_is_redirected(client, method):
    response = getattr(client, method)("/expenses/add", data=VALID)
    assert response.status_code == 302
    assert response.location == "/login"
    assert saved_expenses() == []


@pytest.mark.parametrize("method", ["get", "post"])
def test_deleted_user_is_signed_out(signed_in, user_id, method):
    delete_user(user_id)
    response = getattr(signed_in, method)("/expenses/add", data=VALID)
    assert response.status_code == 302
    assert response.location == "/login"
    with signed_in.session_transaction() as session:
        assert "user_id" not in session
    assert saved_expenses() == []


# --- Form ---

def test_profile_links_to_form(signed_in):
    link = '<a href="/expenses/add" class="btn-primary profile-add-link">Add expense</a>'
    assert link in signed_in.get("/profile").text


def test_empty_form(signed_in):
    before = date.today().isoformat()
    response = signed_in.get("/expenses/add")
    after = date.today().isoformat()

    page = response.text
    assert response.status_code == 200
    assert 'method="post" action="/expenses/add"' in page
    assert f'value="{before}"' in page or f'value="{after}"' in page
    assert re.findall(r'<option value="([^"]*)"', page) == ["", *CATEGORIES]
    assert " selected" not in page
    assert 'role="alert"' not in page
    for field in VALID:
        assert f'<label for="{field}">' in page
        assert f'id="{field}" name="{field}"' in page


def test_form_fields_enforce_the_limits(signed_in):
    page = signed_in.get("/expenses/add").text
    assert 'min="0.01" max="9999999.99" step="0.01"' in page
    assert 'maxlength="200"' in page


def test_form_labels_and_actions(signed_in):
    page = signed_in.get("/expenses/add").text
    assert "Amount (₹)</label>" in page
    assert "Description (optional)</label>" in page
    assert '<option value="">Choose a category</option>' in page
    assert '<button type="submit" class="btn-primary">Add expense</button>' in page
    assert '<a href="/profile" class="btn-ghost">Cancel</a>' in page


def test_stylesheet_is_linked_and_served(signed_in):
    assert 'href="/static/css/add_expense.css"' in signed_in.get("/expenses/add").text
    with signed_in.get("/static/css/add_expense.css") as response:
        assert response.status_code == 200


def test_navbar_shows_name(signed_in):
    page = signed_in.get("/expenses/add").text
    assert '<a href="/profile" class="nav-profile">Asha Rao</a>' in page


def test_categories_match_the_spec():
    assert CATEGORIES == (
        "Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other"
    )


# --- Saving ---

def test_valid_expense_is_saved_and_shown_once(signed_in, user_id):
    response = submit(signed_in)
    assert response.status_code == 302
    assert response.location == "/profile"

    [expense] = saved_expenses()
    assert expense["user_id"] == user_id
    assert expense["amount"] == 250.5
    assert expense["category"] == "Food"
    assert expense["date"] == "2026-11-08"
    assert expense["description"] == "Team lunch"
    assert expense["created_at"]

    profile = signed_in.get("/profile").text
    assert f'role="status">{SUCCESS}</p>' in profile
    assert "Team lunch" in profile
    assert "8 Nov 2026" in profile

    assert SUCCESS not in signed_in.get("/profile").text
    assert len(saved_expenses()) == 1


def test_profile_totals_include_new_expense(signed_in):
    submit(signed_in, amount="100")
    submit(signed_in, amount="50.25")
    submit(signed_in, amount="400", category="Bills")
    page = signed_in.get("/profile").text
    assert '<dd class="profile-stat-value">₹550.25</dd>' in page
    assert '<dd class="profile-stat-value">3</dd>' in page
    assert '<dd class="profile-stat-value">Bills</dd>' in page
    assert '<span class="profile-amount">₹150.25</span>' in page
    assert '<span class="profile-amount">₹400.00</span>' in page


def test_first_expense_replaces_empty_messages(signed_in):
    assert signed_in.get("/profile").text.count("No expenses yet.") == 2
    submit(signed_in)
    assert "No expenses yet." not in signed_in.get("/profile").text


@pytest.mark.parametrize("description", [None, "", "   ", "\t \n"])
def test_blank_description_is_stored_as_null(signed_in, description):
    submit(signed_in, description=description)
    assert saved_expenses()[0]["description"] is None
    assert 'class="profile-description">—</td>' in signed_in.get("/profile").text


def test_fields_are_trimmed(signed_in):
    submit(signed_in, **{name: f"  {value}  " for name, value in VALID.items()})
    [expense] = saved_expenses()
    assert expense["amount"] == 250.5
    assert expense["category"] == "Food"
    assert expense["date"] == "2026-11-08"
    assert expense["description"] == "Team lunch"


@pytest.mark.parametrize(
    ("amount", "saved"), [("0.01", 0.01), ("9999999.99", 9999999.99), ("5", 5), (".5", 0.5)]
)
def test_valid_amounts(signed_in, amount, saved):
    assert submit(signed_in, amount=amount).status_code == 302
    assert saved_expenses()[0]["amount"] == saved


@pytest.mark.parametrize("category", CATEGORIES)
def test_every_category_is_accepted(signed_in, category):
    assert submit(signed_in, category=category).status_code == 302
    assert saved_expenses()[0]["category"] == category


@pytest.mark.parametrize("value", ["2000-01-01", "2024-02-29", "2099-12-31"])
def test_past_leap_day_and_future_dates_are_accepted(signed_in, value):
    assert submit(signed_in, date=value).status_code == 302
    assert saved_expenses()[0]["date"] == value


@pytest.mark.parametrize("description", ["x" * 200, "é" * 200, f"  {'x' * 200}  "])
def test_longest_description_is_accepted(signed_in, description):
    assert submit(signed_in, description=description).status_code == 302
    assert saved_expenses()[0]["description"] == description.strip()


def test_sql_in_description_is_stored_as_text(signed_in):
    payload = "'); DROP TABLE expenses; --"
    submit(signed_in, description=payload)
    assert saved_expenses()[0]["description"] == payload


def test_description_is_escaped_on_profile(signed_in):
    submit(signed_in, description="<script>alert(1)</script>")
    page = signed_in.get("/profile").text
    assert "<script>alert(1)" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_submitted_user_id_is_ignored(signed_in, user_id):
    other_id = create_user("Ravi Shah", "ravi@example.com", "password123")
    signed_in.post(f"/expenses/add?user_id={other_id}", data=VALID | {"user_id": other_id})
    assert [expense["user_id"] for expense in saved_expenses()] == [user_id]


def test_expense_is_not_shown_to_another_user(signed_in):
    submit(signed_in, description="Private purchase")
    sign_in(signed_in, create_user("Ravi Shah", "ravi@example.com", "password123"))
    page = signed_in.get("/profile").text
    assert "Private purchase" not in page
    assert page.count("No expenses yet.") == 2


# --- Errors ---

@pytest.mark.parametrize("field", ["amount", "category", "date"])
@pytest.mark.parametrize("value", [None, "", "   "])
def test_required_fields(signed_in, field, value):
    assert_rejected(submit(signed_in, **{field: value}), REQUIRED_ERROR)


def test_empty_submission(signed_in):
    assert_rejected(signed_in.post("/expenses/add"), REQUIRED_ERROR)


@pytest.mark.parametrize(
    "amount",
    ["0", "0.00", "-5", "+5", "abc", "nan", "inf", "1e5", "10.999", "10000000", "5.", ".",
     "1,000", "1_000", "٣", "9" * 400, "-0.01", "NaN", "Infinity", "0x10", "₹50",
     "5 0", "12.3.4", "0.001", "9999999.999"],
)
def test_invalid_amounts(signed_in, amount):
    assert_rejected(submit(signed_in, amount=amount), AMOUNT_ERROR)


@pytest.mark.parametrize("category", ["food", "FOOD", "Travel", "Food,Bills", "Choose a category"])
def test_invalid_categories(signed_in, category):
    assert_rejected(submit(signed_in, category=category), CATEGORY_ERROR)


@pytest.mark.parametrize(
    "value",
    ["2026-02-30", "hello", "20261108", "2025-02-29", "2026-13-01", "2026-1-5",
     "08-11-2026", "2026/11/08", "2026-11-08T10:00", "2026-W45-1"],
)
def test_invalid_dates(signed_in, value):
    assert_rejected(submit(signed_in, date=value), DATE_ERROR)


def test_description_too_long(signed_in):
    assert_rejected(submit(signed_in, description="x" * 201), DESCRIPTION_ERROR)


def test_only_first_error_is_shown(signed_in):
    invalid = {"amount": "0", "category": "x", "date": "x", "description": "x" * 201}
    assert_rejected(submit(signed_in, **invalid | {"date": ""}), REQUIRED_ERROR)
    assert_rejected(submit(signed_in, **invalid), AMOUNT_ERROR)
    assert_rejected(submit(signed_in, **invalid | {"amount": "1"}), CATEGORY_ERROR)
    assert_rejected(
        submit(signed_in, **invalid | {"amount": "1", "category": "Food"}), DATE_ERROR
    )


def test_submitted_values_are_kept_after_error(signed_in):
    page = submit(signed_in, amount="0", category="Health", description='"><b>Gym').text
    assert 'value="0" required' in page
    assert re.findall(r'<option value="(\w+)" selected>', page) == ["Health"]
    assert 'value="2026-11-08" required' in page
    assert 'value="&#34;&gt;&lt;b&gt;Gym"' in page


@pytest.mark.parametrize(
    ("field", "value"),
    [("amount", "10.999"), ("date", "2026-02-30"), ("description", "x" * 201)],
)
def test_invalid_value_is_kept_after_error(signed_in, field, value):
    response = submit(signed_in, **{field: value})
    assert response.status_code == 400
    assert f'value="{value}"' in response.text
    assert re.findall(r'<option value="(\w+)" selected>', response.text) == ["Food"]


def test_blank_category_stays_unchosen_after_error(signed_in):
    page = submit(signed_in, category="").text
    assert " selected" not in page
    assert 'value="250.50" required' in page


def test_error_is_above_the_fields(signed_in):
    page = submit(signed_in, amount="0").text
    assert page.index('role="alert"') < page.index('name="amount"')


def test_error_leaves_no_success_message(signed_in):
    submit(signed_in, amount="0")
    assert SUCCESS not in signed_in.get("/profile").text


# --- Database helper and files ---

def test_create_expense_returns_new_id(user_id):
    expense_id = create_expense(user_id, 10.0, "Food", "2026-11-08")
    [expense] = saved_expenses()
    assert expense["id"] == expense_id
    assert expense["description"] is None


def test_create_expense_rejects_unknown_user(app):
    with pytest.raises(sqlite3.IntegrityError):
        create_expense(999, 10.0, "Food", "2026-11-08")


@pytest.mark.parametrize("user_exists", [True, False])
def test_create_expense_closes_its_connection(user_id, monkeypatch, user_exists):
    opened = []

    def tracking_get_db():
        opened.append(get_db())
        return opened[-1]

    monkeypatch.setattr(db, "get_db", tracking_get_db)
    if user_exists:
        create_expense(user_id, 10.0, "Food", "2026-11-08")
    else:
        with pytest.raises(sqlite3.IntegrityError):
            create_expense(999, 10.0, "Food", "2026-11-08")

    [conn] = opened
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")


@pytest.mark.parametrize("name", ["templates/add_expense.html", "static/css/add_expense.css"])
def test_page_files_have_no_hex_colours_or_inline_styles(name):
    source = (Path(__file__).resolve().parent.parent / name).read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", source)
    assert "<style" not in source
    assert "style=" not in source
