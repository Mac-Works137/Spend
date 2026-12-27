import os
import re
import sqlite3
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import create_user, get_db, get_user_by_email, init_db, seed_db

app = Flask(__name__)
# The fallback is public, so any real deployment must set SECRET_KEY.
app.secret_key = os.environ.get("SECRET_KEY") or "dev-only-insecure-key"
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

MIN_PASSWORD_LENGTH = 8
# name@domain.tld, with no whitespace and no empty domain labels
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+")

# Placeholder data for the profile page. Step 5 replaces it with real queries.
PROFILE_USER = {
    "name": "Demo User",
    "email": "demo@spendly.com",
    "initials": "DU",
    "member_since": "November 2026",
}
PROFILE_STATS = {"total_spent": 7844.5, "transaction_count": 8, "top_category": "Shopping"}
PROFILE_TRANSACTIONS = [  # newest first
    {"date": "28 Nov 2026", "description": "Weekly groceries",
     "category": "Food", "amount": 1275.5},
    {"date": "24 Nov 2026", "description": "Gift wrap and card",
     "category": "Other", "amount": 300.0},
    {"date": "20 Nov 2026", "description": "Running shoes",
     "category": "Shopping", "amount": 2499.0},
    {"date": "16 Nov 2026", "description": "Movie ticket",
     "category": "Entertainment", "amount": 350.0},
    {"date": "12 Nov 2026", "description": "Pharmacy",
     "category": "Health", "amount": 620.0},
    {"date": "8 Nov 2026", "description": "Electricity bill",
     "category": "Bills", "amount": 1850.0},
    {"date": "4 Nov 2026", "description": "Metro card recharge",
     "category": "Transport", "amount": 500.0},
    {"date": "1 Nov 2026", "description": "Lunch with friends",
     "category": "Food", "amount": 450.0},
]
PROFILE_CATEGORIES = [  # largest first
    {"name": "Shopping", "total": 2499.0},
    {"name": "Bills", "total": 1850.0},
    {"name": "Food", "total": 1725.5},
    {"name": "Health", "total": 620.0},
    {"name": "Transport", "total": 500.0},
    {"name": "Entertainment", "total": 350.0},
    {"name": "Other", "total": 300.0},
]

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
    return render_template(
        "profile.html",
        user=PROFILE_USER,
        stats=PROFILE_STATS,
        transactions=PROFILE_TRANSACTIONS,
        categories=PROFILE_CATEGORIES,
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
