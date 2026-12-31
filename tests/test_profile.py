import re
from contextlib import closing
from html.parser import HTMLParser
from pathlib import Path

import pytest

from app import build_categories, build_stats, build_transactions, format_date, get_initials
from database.db import (
    create_user,
    get_category_totals,
    get_db,
    get_expense_stats,
    get_recent_expenses,
    get_user_by_email,
    seed_db,
)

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


# --- Date filter (Step 6) ---

INVALID_DATES_MESSAGE = "Please enter valid dates."
DATE_ORDER_MESSAGE = "The start date must be on or before the end date."
PERIOD_EMPTY_TEXT = "No expenses in this period."


class FilterPage(HTMLParser):
    """Collect the fields, labels, submit buttons, links, forms and alerts of a page."""

    def __init__(self, html):
        super().__init__()
        self.forms, self.links, self.buttons, self.alerts = [], [], [], []
        self.fields, self.labels, self.wrapped = {}, {}, set()
        self._open = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.forms.append(attrs)
        if tag == "input":
            self.fields[attrs.get("name")] = attrs
            if any(entry[0] == "label" for entry in self._open):
                self.wrapped.add(attrs.get("name"))
        elif tag not in ("br", "hr", "img", "link", "meta"):
            self._open.append([tag, attrs, ""])

    def handle_data(self, data):
        for entry in self._open:
            entry[2] += data

    def handle_endtag(self, tag):
        while any(entry[0] == tag for entry in self._open):
            name, attrs, text = self._open.pop()
            text = " ".join(text.split())
            if name == "a":
                self.links.append((text, attrs.get("href")))
            in_form = any(entry[0] == "form" for entry in self._open)
            if name == "button" and in_form and attrs.get("type", "submit") == "submit":
                self.buttons.append(text)
            if name == "label":
                self.labels[attrs.get("for")] = text
            if attrs.get("role") == "alert":
                self.alerts.append(text)
            if name == tag:
                break

    def value(self, name):
        return self.fields[name].get("value") or ""

    def clear_links(self):
        return [href for text, href in self.links if text == "Clear"]


def get_profile(client, status=200, **params):
    """Request /profile; pass date_from and date_to as the `from` and `to` parameters."""
    names = {"date_from": "from", "date_to": "to"}
    query = {names.get(key, key): value for key, value in params.items()}
    response = client.get("/profile", query_string=query)
    assert response.status_code == status
    return response.text


def listed_items(html):
    """Numbers of the "Item N" transactions, in the order they appear."""
    return [int(number) for number in re.findall(r"\bItem (\d+)\b", html)]


def assert_summary(html, total, count, top="Food"):
    assert stat(total) in html
    assert stat(count) in html
    assert stat(top) in html


def assert_all_twelve(html):
    """The all-time page for add_twelve_expenses."""
    assert_summary(html, "₹78.00", "12")
    assert listed_items(html) == list(range(12, 2, -1))


@pytest.mark.parametrize("params", [
    {},
    {"date_from": "", "date_to": ""},
    {"date_from": ""},
    {"date_to": ""},
    {"date_from": "   ", "date_to": "\t\n"},
])
def test_filter_without_dates_shows_all_time(signed_in, user_id, params):
    add_twelve_expenses(user_id)
    html = get_profile(signed_in, **params)
    page = FilterPage(html)
    assert_all_twelve(html)
    assert page.alerts == []
    assert page.value("from").strip() == ""
    assert page.value("to").strip() == ""
    assert PERIOD_EMPTY_TEXT not in html


@pytest.mark.parametrize("params", [{}, {"date_from": "", "date_to": ""}])
def test_filter_without_dates_has_empty_fields_and_no_clear_link(signed_in, params):
    page = FilterPage(get_profile(signed_in, **params))
    assert page.value("from") == ""
    assert page.value("to") == ""
    assert page.clear_links() == []


def test_filter_form_markup(signed_in):
    html = get_profile(signed_in)
    page = FilterPage(html)
    assert len(page.forms) == 1
    assert page.forms[0].get("method", "").lower() == "get"
    assert page.forms[0].get("action") == "/profile"
    for name in ("from", "to"):
        field = page.fields[name]
        assert field.get("type") == "date"
        assert name in page.wrapped or page.labels.get(field.get("id")), f"{name} has no label"
    assert "Apply" in page.buttons
    assert html.index("asha@example.com") < html.index("<form") < html.index(stat("₹0.00"))


@pytest.mark.parametrize("params, days, total", [
    ({"date_from": "2026-11-05", "date_to": "2026-11-07"}, [7, 6, 5], "₹18.00"),
    ({"date_from": "2026-11-06", "date_to": "2026-11-06"}, [6], "₹6.00"),
    ({"date_from": "2026-11-09"}, [12, 11, 10, 9], "₹42.00"),
    ({"date_from": "2026-11-09", "date_to": ""}, [12, 11, 10, 9], "₹42.00"),
    ({"date_to": "2026-11-04"}, [4, 3, 2, 1], "₹10.00"),
    ({"date_from": "  ", "date_to": "2026-11-04"}, [4, 3, 2, 1], "₹10.00"),
    ({"date_from": " 2026-11-05 ", "date_to": "\t2026-11-07\n"}, [7, 6, 5], "₹18.00"),
])
def test_filter_limits_stats_and_transactions(signed_in, user_id, params, days, total):
    add_twelve_expenses(user_id)
    html = get_profile(signed_in, **params)
    page = FilterPage(html)
    assert listed_items(html) == days
    assert_summary(html, total, str(len(days)))
    assert page.alerts == []
    for name, key in (("from", "date_from"), ("to", "date_to")):
        assert page.value(name).strip() == params.get(key, "").strip()
    assert page.clear_links() == ["/profile"]


def test_filter_lists_ten_newest_but_totals_the_whole_range(signed_in, user_id):
    add_twelve_expenses(user_id)
    add_expense(user_id, amount=500.0, date="2026-10-31", description="Item 99")
    add_expense(user_id, amount=500.0, date="2026-11-13", description="Item 100")
    html = get_profile(signed_in, date_from="2026-11-01", date_to="2026-11-12")
    assert_all_twelve(html)


def test_filter_category_totals_include_expenses_that_are_not_listed(signed_in, user_id):
    add_twelve_expenses(user_id)
    # Older than the ten listed expenses, but still in the range.
    add_expense(user_id, amount=500.0, category="Bills", date="2026-11-01", description="Rent")
    html = get_profile(signed_in, date_from="2026-11-01", date_to="2026-11-12")
    assert "Rent" not in html
    assert_summary(html, "₹578.00", "13", top="Bills")
    assert html.count("₹500.00") == 1
    assert html.count("₹78.00") == 1


def test_filter_keeps_latest_added_first_on_the_same_date(signed_in, user_id):
    add_expense(user_id, description="Item 1")
    add_expense(user_id, description="Item 2")
    html = get_profile(signed_in, date_from="2026-11-08", date_to="2026-11-08")
    assert listed_items(html) == [2, 1]


def test_filter_applies_to_category_totals_and_top_category(signed_in, user_id):
    # Category totals differ from every single amount, so each appears only once.
    for amount, category in ((10, "Food"), (25, "Food"), (40, "Bills"), (45, "Bills")):
        add_expense(user_id, amount=amount, category=category, date="2026-11-08")
    add_expense(user_id, amount=100, category="Food", date="2026-10-01")
    add_expense(user_id, amount=500, category="Shopping", date="2026-12-01")

    html = get_profile(signed_in, date_from="2026-11-01", date_to="2026-11-30")

    assert_summary(html, "₹120.00", "4", top="Bills")
    assert html.count("₹85.00") == 1
    assert html.count("₹35.00") == 1
    assert html.index("₹85.00") < html.index("₹35.00"), "Expected largest category first"
    assert html.count("<progress") == 2
    assert "Shopping" not in html


@pytest.mark.parametrize("params", [
    {"date_from": "2026-12-01", "date_to": "2026-12-31"},
    {"date_from": "2026-12-01"},
    {"date_to": "2026-10-31"},
])
def test_filter_range_without_expenses(signed_in, user_id, params):
    add_twelve_expenses(user_id)
    html = get_profile(signed_in, **params)
    assert_summary(html, "₹0.00", "0", top="—")
    assert html.count(PERIOD_EMPTY_TEXT) == 2
    assert "No expenses yet." not in html
    assert listed_items(html) == []
    assert "<progress" not in html
    assert FilterPage(html).alerts == []


@pytest.mark.parametrize("params, status, shown, hidden", [
    ({}, 200, "No expenses yet.", PERIOD_EMPTY_TEXT),
    ({"date_from": "2026-11-01"}, 200, PERIOD_EMPTY_TEXT, "No expenses yet."),
    ({"date_from": "hello"}, 400, "No expenses yet.", PERIOD_EMPTY_TEXT),
])
def test_filter_empty_messages_for_user_without_expenses(
    signed_in, params, status, shown, hidden
):
    html = get_profile(signed_in, status, **params)
    assert html.count(shown) == 2
    assert hidden not in html


@pytest.mark.parametrize("field", ["date_from", "date_to"])
@pytest.mark.parametrize("bad", [
    "2026-02-30",
    "2026-13-01",
    "hello",
    "20261108",
    "2026-1-5",
    "08-11-2026",
    "2026-W45-7",
    "2026-11-08T00:00",
    "2026-11-08' OR '1'='1",
])
def test_filter_invalid_date_shows_error_and_all_time_data(signed_in, user_id, field, bad):
    add_twelve_expenses(user_id)
    other = "date_to" if field == "date_from" else "date_from"
    # The valid other date would hide some expenses if it were still applied.
    params = {field: bad, other: "2026-11-05"}

    html = get_profile(signed_in, 400, **params)

    page = FilterPage(html)
    assert page.alerts == [INVALID_DATES_MESSAGE]
    assert DATE_ORDER_MESSAGE not in html
    assert_all_twelve(html)
    assert page.value("from") == params["date_from"]
    assert page.value("to") == params["date_to"]
    assert page.clear_links() == ["/profile"]


@pytest.mark.parametrize("params", [
    {"date_from": "hello"},
    {"date_to": "2026-02-30"},
    {"date_from": "hello", "date_to": "2026-02-30"},
])
def test_filter_invalid_dates_show_one_message(signed_in, user_id, params):
    add_twelve_expenses(user_id)
    html = get_profile(signed_in, 400, **params)
    assert FilterPage(html).alerts == [INVALID_DATES_MESSAGE]
    assert html.count(INVALID_DATES_MESSAGE) == 1
    assert_all_twelve(html)


@pytest.mark.parametrize("date_from, date_to", [
    ("2026-11-07", "2026-11-06"),
    ("2027-01-01", "2026-12-31"),
])
def test_filter_start_after_end_shows_error_and_all_time_data(
    signed_in, user_id, date_from, date_to
):
    add_twelve_expenses(user_id)
    html = get_profile(signed_in, 400, date_from=date_from, date_to=date_to)
    page = FilterPage(html)
    assert page.alerts == [DATE_ORDER_MESSAGE]
    # The error and the form share a card, so no section ends between them.
    assert "</section>" not in html[html.index('role="alert"'):html.index("<form")]
    assert INVALID_DATES_MESSAGE not in html
    assert PERIOD_EMPTY_TEXT not in html
    assert_all_twelve(html)
    assert page.value("from") == date_from
    assert page.value("to") == date_to
    assert page.clear_links() == ["/profile"]


def test_filter_clear_link_returns_to_all_time(signed_in, user_id):
    add_twelve_expenses(user_id)
    filtered = get_profile(signed_in, date_from="2026-11-05", date_to="2026-11-07")
    [href] = FilterPage(filtered).clear_links()
    assert_all_twelve(signed_in.get(href).text)


@pytest.mark.parametrize("params, status", [
    ({"date_from": "2026-11-01", "date_to": "2026-11-30"}, 200),
    ({"date_from": "2026-12-01"}, 200),
    ({"date_from": "hello"}, 400),
])
def test_filter_leaves_user_card_unchanged(signed_in, user_id, params, status):
    execute("UPDATE users SET created_at = ? WHERE id = ?", ("2026-09-03 10:20:30", user_id))
    html = get_profile(signed_in, status, **params)
    for text in ("Asha Rao", "asha@example.com", "Member since September 2026"):
        assert text in html
    assert "style=" not in html


@pytest.mark.parametrize("field", ["date_from", "date_to"])
@pytest.mark.parametrize("payload", [
    "<script>alert(1)</script>",
    '"><script>alert(1)</script>',
])
def test_filter_submitted_script_is_escaped(signed_in, field, payload):
    html = get_profile(signed_in, 400, **{field: payload})
    assert "<script>alert" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert FilterPage(html).value(field.removeprefix("date_")) == payload


@pytest.mark.parametrize("params, status", [
    ({"date_from": "2026-11-01", "date_to": "2026-11-30"}, 200),
    ({"date_from": "2026-11-01"}, 200),
    ({"date_to": "2026-11-30"}, 200),
    ({"date_from": "hello"}, 400),
    ({"date_from": "2026-11-30", "date_to": "2026-11-01"}, 400),
])
def test_filter_never_shows_another_users_expenses(signed_in, user_id, params, status):
    other_id = create_user("Ravi Nair", "ravi@example.com", "password123")
    add_expense(user_id, amount=120.0, description="Asha lunch")
    add_expense(other_id, amount=999.0, category="Bills", description="Ravi rent")

    html = get_profile(signed_in, status, user_id=other_id, **params)

    assert "Asha lunch" in html
    assert_summary(html, "₹120.00", "1")
    assert "Ravi" not in html
    assert "Bills" not in html
    assert "₹999.00" not in html


@pytest.mark.parametrize("query", [
    "from=2026-11-01",
    "to=2026-11-30",
    "from=2026-11-01&to=2026-11-30",
    "from=&to=",
    "from=hello",
    "from=2026-11-30&to=2026-11-01",
])
def test_filter_signed_out_visitor_is_redirected(client, query):
    response = client.get(f"/profile?{query}")
    assert response.status_code == 302
    assert response.location == "/login"


def test_filter_seeded_demo_example(client):
    seed_db()
    sign_in(client, get_user_by_email("demo@spendly.com")["id"])
    # Read the seeded month back, so a run across a month boundary cannot fail.
    with closing(get_db()) as conn:
        month = conn.execute(
            "SELECT date FROM expenses WHERE description = ?", ("Electricity bill",)
        ).fetchone()[0][:7]

    html = get_profile(client, date_from=f"{month}-08", date_to=f"{month}-16")

    assert_summary(html, "₹2,820.00", "3", top="Bills")
    for text in ("Electricity bill", "Pharmacy", "Movie ticket"):
        assert text in html
    for text in (
        "Lunch with friends",
        "Metro card recharge",
        "Running shoes",
        "Gift wrap and card",
        "Weekly groceries",
        "Shopping",
    ):
        assert text not in html
    # Once in the transactions and once in the category totals.
    for amount in ("₹1,850.00", "₹620.00", "₹350.00"):
        assert html.count(amount) == 2
    assert html.count("<progress") == 3


def all_rows():
    with closing(get_db()) as conn:
        return [
            [tuple(row) for row in conn.execute(query)]
            for query in ("SELECT * FROM users", "SELECT * FROM expenses")
        ]


@pytest.mark.parametrize("params, status", [
    ({"date_from": "2026-11-05", "date_to": "2026-11-07"}, 200),
    ({"date_from": "2026-11-07", "date_to": "2026-11-05"}, 400),
    ({"date_from": "'; DELETE FROM expenses; --"}, 400),
])
def test_filter_does_not_change_the_database(signed_in, user_id, params, status):
    add_twelve_expenses(user_id)
    before = all_rows()
    get_profile(signed_in, status, **params)
    assert all_rows() == before


# --- Date filter: database helpers ---

@pytest.fixture
def dated_expenses(user_id):
    """Five expenses around 10 to 20 March, plus another user's on the same dates."""
    other_id = create_user("Ravi Nair", "ravi@example.com", "password123")
    for date, amount, category in (
        ("2025-03-09", 100.0, "Food"),
        ("2025-03-10", 200.0, "Food"),
        ("2025-03-15", 50.25, "Transport"),
        ("2025-03-20", 400.0, "Bills"),
        ("2025-03-21", 800.0, "Health"),
    ):
        add_expense(user_id, amount=amount, category=category, date=date)
        add_expense(other_id, amount=7777.0, category=category, date=date)


@pytest.mark.parametrize("bounds, total, count, categories", [
    ({}, 1550.25, 5,
     [("Health", 800), ("Bills", 400), ("Food", 300), ("Transport", 50.25)]),
    ({"date_from": "2025-03-10", "date_to": "2025-03-20"}, 650.25, 3,
     [("Bills", 400), ("Food", 200), ("Transport", 50.25)]),
    ({"date_from": "2025-03-20"}, 1200, 2, [("Health", 800), ("Bills", 400)]),
    ({"date_to": "2025-03-10"}, 300, 2, [("Food", 300)]),
    ({"date_from": "2025-03-15", "date_to": "2025-03-15"}, 50.25, 1, [("Transport", 50.25)]),
    ({"date_from": "2030-01-01"}, 0, 0, []),
])
def test_stats_and_category_helpers_respect_dates(
    dated_expenses, user_id, bounds, total, count, categories
):
    stats = get_expense_stats(user_id, **bounds)
    assert stats["total_spent"] == pytest.approx(total)
    assert stats["transaction_count"] == count
    totals = get_category_totals(user_id, **bounds)
    assert [(row["name"], row["total"]) for row in totals] == categories


@pytest.mark.parametrize("arguments, amounts", [
    ({}, [800, 400, 50.25, 200, 100]),
    ({"date_from": "2025-03-10", "date_to": "2025-03-20"}, [400, 50.25, 200]),
    ({"date_from": "2025-03-20"}, [800, 400]),
    ({"date_to": "2025-03-10"}, [200, 100]),
    ({"limit": 2, "date_to": "2025-03-20"}, [400, 50.25]),
    ({"date_from": "2030-01-01"}, []),
])
def test_recent_expenses_helper_respects_dates_and_limit(
    dated_expenses, user_id, arguments, amounts
):
    rows = get_recent_expenses(user_id, **arguments)
    assert [row["amount"] for row in rows] == amounts


def test_recent_expenses_helper_defaults_to_ten_within_dates(user_id):
    add_twelve_expenses(user_id)
    rows = get_recent_expenses(user_id, date_from="2026-11-01")
    assert [row["amount"] for row in rows] == list(range(12, 2, -1))
