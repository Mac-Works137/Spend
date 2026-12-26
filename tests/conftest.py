import tempfile
from pathlib import Path

import pytest

from database import db

# Importing app creates and seeds the database, so redirect it to a temporary
# file first. This keeps tests away from the real expense_tracker.db.
_import_dir = tempfile.TemporaryDirectory()
db.DB_PATH = Path(_import_dir.name) / "import.db"

from app import app as flask_app  # noqa: E402


@pytest.fixture
def app(tmp_path, monkeypatch):
    """The app with a fresh, empty database. pytest-flask builds `client` from it."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setitem(flask_app.config, "TESTING", True)
    db.init_db()
    return flask_app
