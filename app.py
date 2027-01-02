import os
import re
import sqlite3
from datetime import date, datetime
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import (
    CATEGORIES,
    create_expense,
    create_user,
    get_category_totals,
    get_expense_stats,
    get_recent_expenses,
    get_user_by_email,
    get_user_by_id,
    init_db,
    seed_db,
)

app = Flask(__name__)
# The fallback is public, so any real deployment must set SECRET_KEY.
app.secret_key = os.environ.get("SECRET_KEY") or "dev-only-insecure-key"
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

MIN_PASSWORD_LENGTH = 8
# name@domain.tld, with no whitespace and no empty domain labels
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+")

MIN_AMOUNT = 0.01
MAX_AMOUNT = 9_999_999.99
# Plain digits with up to 2 decimals. \d would also match non-ASCII digits.
AMOUNT_PATTERN = re.compile(r"[0-9]+(\.[0-9]{1,2})?|\.[0-9]{1,2}")
MAX_DESCRIPTION_LENGTH = 200

NO_VALUE = "—"  # shown where there is nothing to display

with app.app_context():
    init_db()
    seed_db()


def validate_registration(name, email, password):
    """Return an error message for invalid input, or None if it is valid."""
    if not name or not email or not password.strip():
        return "Name, email and password are all required."
    if not EMAIL_PATTERN.fullmatch(email):
        return "Please enter a valid email address."
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    return None


def is_iso_date(value):
    """Return True if value is a real date written exactly as YYYY-MM-DD."""
    try:
        # Newer Pythons also parse forms like "20261108", so compare the result.
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def validate_date_range(date_from, date_to):
    """Return an error message for an invalid range, or None if it is valid.

    A blank date means no limit on that side.
    """
    if not all(is_iso_date(value) for value in (date_from, date_to) if value):
        return "Please enter valid dates."
    if date_from and date_to and date_from > date_to:
        return "The start date must be on or before the end date."
    return None


def read_date_range(args):
    """Return (date_from, date_to, error) from the `from` and `to` query parameters."""
    date_from = args.get("from", "").strip()
    date_to = args.get("to", "").strip()
    return date_from, date_to, validate_date_range(date_from, date_to)


def validate_expense(amount, category, expense_date, description):
    """Return an error message for invalid input, or None if it is valid.

    Pass every value as trimmed text.
    """
    if not amount or not category or not expense_date:
        return "Amount, category and date are required."
    # Check the text first: float() also accepts "nan", "inf" and "1e5".
    if (
        not AMOUNT_PATTERN.fullmatch(amount)
        or not MIN_AMOUNT <= float(amount) <= MAX_AMOUNT
    ):
        return (
            f"Please enter an amount between {MIN_AMOUNT} and {MAX_AMOUNT:,}, "
            "with up to 2 decimal places."
        )
    if category not in CATEGORIES:
        return "Please choose a category from the list."
    if not is_iso_date(expense_date):
        return "Please enter a valid date."
    if len(description) > MAX_DESCRIPTION_LENGTH:
        return (
            f"Description must be {MAX_DESCRIPTION_LENGTH} "
            "characters or fewer."
        )
    return None


def signed_out_only(view):
    """Redirect signed-in users to their profile instead of running the view."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if session.get("user_id"):
            return redirect(url_for("profile"))
        return view(*args, **kwargs)
    return wrapper


def login_required(view):
    """Redirect signed-out visitors to the login page instead of running the view."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


def get_signed_in_user():
    """Return the signed-in user, or None if the account no longer exists.

    Clears the session in that case, or /login would redirect straight back.
    """
    user = get_user_by_id(session["user_id"])
    if user is None:
        session.clear()
    return user


# ------------------------------------------------------------------ #
# Profile page data                                                   #
# ------------------------------------------------------------------ #

def format_date(value):
    """Format an ISO date for display: "2026-11-08" becomes "8 Nov 2026"."""
    day = date.fromisoformat(value)
    return f"{day.day} {day:%b %Y}"


def format_month(value):
    """Format a timestamp: "2026-11-03 10:20:30" becomes "November 2026"."""
    return f"{datetime.fromisoformat(value):%B %Y}"


def get_initials(name):
    """Return the uppercase initials of the first and last words of a name."""
    words = name.split()
    letters = words[0][0] + (words[-1][0] if len(words) > 1 else "")
    return letters.upper()


def build_user_card(user):
    """Return only the user fields the page shows, never the password hash."""
    return {
        "name": user["name"],
        "email": user["email"],
        "initials": get_initials(user["name"]),
        "member_since": format_month(user["created_at"]),
    }


def build_transactions(user_id, date_from=None, date_to=None):
    """Return the newest expenses in the range, with dates formatted for display."""
    expenses = get_recent_expenses(user_id, date_from=date_from, date_to=date_to)
    return [
        {
            "date": format_date(expense["date"]),
            "description": expense["description"],
            "category": expense["category"],
            "amount": expense["amount"],
        }
        for expense in expenses
    ]


def build_stats(user_id, categories, date_from=None, date_to=None):
    """Return the summary stats for the range.

    `categories` must cover the same range and be sorted largest first.
    """
    stats = get_expense_stats(user_id, date_from=date_from, date_to=date_to)
    return {
        "total_spent": stats["total_spent"],
        "transaction_count": stats["transaction_count"],
        "top_category": categories[0]["name"] if categories else NO_VALUE,
    }


def build_categories(user_id, date_from=None, date_to=None):
    """Return the user's total per category in the range, largest first."""
    totals = get_category_totals(user_id, date_from=date_from, date_to=date_to)
    return [dict(row) for row in totals]


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
@signed_out_only
def register():
    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    error = validate_registration(name, email, password)
    if error:
        return render_template("register.html", error=error, name=name, email=email), 400

    try:
        create_user(name, email, password)
    except sqlite3.IntegrityError:
        error = "An account with this email already exists."
        return render_template("register.html", error=error, name=name, email=email), 409

    flash("Account created. Please sign in.", "success")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
@signed_out_only
def login():
    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password.strip():
        error = "Email and password are required."
        return render_template("login.html", error=error, email=email), 400

    user = get_user_by_email(email)
    if user is None or not check_password_hash(user["password_hash"], password):
        # Same message for both cases, so it doesn't reveal which emails exist.
        error = "Incorrect email or password."
        return render_template("login.html", error=error, email=email), 401

    session.clear()
    session["user_id"] = user["id"]
    return redirect(url_for("profile"))


@app.route("/logout")
def logout():
    # Clear first: the flashed message is stored in the session too.
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("login"))


@app.route("/profile")
@login_required
def profile():
    user = get_signed_in_user()
    if user is None:
        return redirect(url_for("login"))

    date_from, date_to, error = read_date_range(request.args)
    period = {"date_from": date_from or None, "date_to": date_to or None}
    if error:
        period = {}  # ignore an invalid range and show all-time data

    categories = build_categories(user["id"], **period)
    page = render_template(
        "profile.html",
        user=build_user_card(user),
        stats=build_stats(user["id"], categories, **period),
        transactions=build_transactions(user["id"], **period),
        categories=categories,
        date_from=date_from,
        date_to=date_to,
        error=error,
    )
    return page, 400 if error else 200


@app.route("/analytics")
@login_required
def analytics():
    user = get_signed_in_user()
    if user is None:
        return redirect(url_for("login"))
    return render_template("analytics.html", user=build_user_card(user))


@app.route("/expenses/add", methods=["GET", "POST"])
@login_required
def add_expense():
    user = get_signed_in_user()
    if user is None:
        return redirect(url_for("login"))

    page = {
        "user": build_user_card(user),
        "categories": CATEGORIES,
        "min_amount": MIN_AMOUNT,
        "max_amount": MAX_AMOUNT,
        "max_description_length": MAX_DESCRIPTION_LENGTH,
    }
    if request.method == "GET":
        form = {"date": date.today().isoformat()}
        return render_template("add_expense.html", form=form, **page)

    fields = ("amount", "category", "date", "description")
    form = {field: request.form.get(field, "").strip() for field in fields}
    error = validate_expense(
        form["amount"], form["category"], form["date"], form["description"]
    )
    if error:
        return render_template(
            "add_expense.html", form=form, error=error, **page
        ), 400

    create_expense(
        user["id"],
        float(form["amount"]),
        form["category"],
        form["date"],
        form["description"] or None,
    )
    flash("Expense added.", "success")
    return redirect(url_for("profile"))


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
