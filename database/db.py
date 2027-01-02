import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from werkzeug.security import generate_password_hash

DB_PATH = Path(__file__).resolve().parent.parent / "expense_tracker.db"

CREATE_USERS = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT DEFAULT (datetime('now'))
)
"""

CREATE_EXPENSES = """
CREATE TABLE IF NOT EXISTS expenses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    amount      REAL NOT NULL,
    category    TEXT NOT NULL,
    date        TEXT NOT NULL,
    description TEXT,
    created_at  TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id)
)
"""

# The fixed expense categories, in the order forms list them.
CATEGORIES = (
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
)

# (day of month, amount, category, description)
# Days stop at 28 so the dates are valid in every month.
SAMPLE_EXPENSES = [
    (1, 450.0, "Food", "Lunch with friends"),
    (4, 500.0, "Transport", "Metro card recharge"),
    (8, 1850.0, "Bills", "Electricity bill"),
    (12, 620.0, "Health", "Pharmacy"),
    (16, 350.0, "Entertainment", "Movie ticket"),
    (20, 2499.0, "Shopping", "Running shoes"),
    (24, 300.0, "Other", "Gift wrap and card"),
    (28, 1275.5, "Food", "Weekly groceries"),
]


def get_db():
    """Return a SQLite connection. The caller must close it."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables if they don't exist. Safe to call repeatedly."""
    with closing(get_db()) as conn, conn:
        conn.execute(CREATE_USERS)
        conn.execute(CREATE_EXPENSES)


def create_user(name, email, password):
    """Insert a user with a hashed password and return the new id.

    Pass an email that is already trimmed and lowercased: the UNIQUE constraint
    is case-sensitive. Raises sqlite3.IntegrityError if the email is taken.
    """
    password_hash = generate_password_hash(password)
    with closing(get_db()) as conn, conn:
        return conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, password_hash),
        ).lastrowid


def get_user_by_email(email):
    """Return the user with this email, or None.

    Pass an email that is already trimmed and lowercased.
    """
    with closing(get_db()) as conn:
        return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def get_user_by_id(user_id):
    """Return the user with this id, or None."""
    with closing(get_db()) as conn:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def create_expense(user_id, amount, category, expense_date, description=None):
    """Insert an expense and return the new id.

    Pass values that are already validated, with the date as YYYY-MM-DD.
    Raises sqlite3.IntegrityError if the user does not exist.
    """
    with closing(get_db()) as conn, conn:
        return conn.execute(
            "INSERT INTO expenses "
            "(user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category, expense_date, description),
        ).lastrowid


# Shared by the expense queries below, so they always cover the same rows.
# Parameters: user_id, date_from, date_to. The dates are inclusive YYYY-MM-DD
# strings. None means no limit on that side: COALESCE then compares the date
# with itself.
WHERE_USER_AND_DATES = (
    "WHERE user_id = ? "
    "AND date >= COALESCE(?, date) AND date <= COALESCE(?, date) "
)


def get_recent_expenses(user_id, limit=10, date_from=None, date_to=None):
    """Return the user's newest expenses in the date range, latest first."""
    with closing(get_db()) as conn:
        return conn.execute(
            "SELECT date, description, category, amount FROM expenses "
            + WHERE_USER_AND_DATES +
            "ORDER BY date DESC, id DESC LIMIT ?",
            (user_id, date_from, date_to, limit),
        ).fetchall()


def get_expense_stats(user_id, date_from=None, date_to=None):
    """Return total_spent and transaction_count for the date range (0 if none)."""
    with closing(get_db()) as conn:
        return conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total_spent, "
            "COUNT(*) AS transaction_count FROM expenses "
            + WHERE_USER_AND_DATES,
            (user_id, date_from, date_to),
        ).fetchone()


def get_category_totals(user_id, date_from=None, date_to=None):
    """Return the user's total per category in the date range, largest first."""
    with closing(get_db()) as conn:
        # Round so float error can't break ties that should sort by name.
        return conn.execute(
            "SELECT category AS name, ROUND(SUM(amount), 2) AS total FROM expenses "
            + WHERE_USER_AND_DATES +
            "GROUP BY category ORDER BY total DESC, name",
            (user_id, date_from, date_to),
        ).fetchall()


def seed_db():
    """Insert the demo user and sample expenses if there are no users yet."""
    with closing(get_db()) as conn, conn:
        # Lock before checking, so two processes starting together can't both seed.
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return

        user_id = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            ("Demo User", "demo@spendly.com", generate_password_hash("demo123")),
        ).lastrowid

        today = date.today()
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                (user_id, amount, category, today.replace(day=day).isoformat(), description)
                for day, amount, category, description in SAMPLE_EXPENSES
            ],
        )
