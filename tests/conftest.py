import tempfile
from pathlib import Path

import pytest

from database import db

# app.py runs init_db()/seed_db() when imported. Point the DB at a throwaway
# file first so importing it never touches the real expense_tracker.db.
db.DB_PATH = Path(tempfile.mkdtemp()) / "import_time.db"


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    return db.DB_PATH


@pytest.fixture
def app(tmp_db):
    """Flask app backed by a fresh, seeded temporary database."""
    from app import app as flask_app

    flask_app.config.update(TESTING=True)
    db.init_db()
    db.seed_db()
    return flask_app
