import os
import re
import sqlite3
from datetime import date, datetime
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import (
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


def build_transactions(user_id):
    """Return the user's newest expenses, with dates formatted for display."""
    return [
        {
            "date": format_date(expense["date"]),
            "description": expense["description"],
            "category": expense["category"],
            "amount": expense["amount"],
        }
        for expense in get_recent_expenses(user_id)
    ]


def build_stats(user_id, categories):
    """Return the summary stats. `categories` must be sorted largest first."""
    stats = get_expense_stats(user_id)
    return {
        "total_spent": stats["total_spent"],
        "transaction_count": stats["transaction_count"],
        "top_category": categories[0]["name"] if categories else NO_VALUE,
    }


def build_categories(user_id):
    """Return the user's total per category, largest first."""
    return [dict(row) for row in get_category_totals(user_id)]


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
    user = get_user_by_id(session["user_id"])
    if user is None:
        # The account no longer exists. Clear first, or /login redirects back here.
        session.clear()
        return redirect(url_for("login"))

    categories = build_categories(user["id"])
    return render_template(
        "profile.html",
        user=build_user_card(user),
        stats=build_stats(user["id"], categories),
        transactions=build_transactions(user["id"]),
        categories=categories,
    )


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
