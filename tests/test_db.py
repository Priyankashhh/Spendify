import re
import sqlite3
from datetime import date

import pytest
from werkzeug.security import check_password_hash

from database import db


def _scalar(sql, params=()):
    conn = db.get_db()
    try:
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()


def test_init_creates_tables(tmp_db):
    db.init_db()
    conn = db.get_db()
    names = {
        r["name"]
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    conn.close()
    assert {"users", "expenses"} <= names


def test_init_idempotent(tmp_db):
    db.init_db()
    db.init_db()
    assert _scalar("SELECT COUNT(*) FROM users") == 0


def test_get_db_row_factory_and_fk(tmp_db):
    conn = db.get_db()
    try:
        assert conn.row_factory is sqlite3.Row
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()


def test_seed_inserts_demo_data(tmp_db):
    db.init_db()
    db.seed_db()
    assert _scalar("SELECT COUNT(*) FROM users") == 1
    assert _scalar("SELECT email FROM users") == "demo@spendly.com"
    assert _scalar("SELECT COUNT(*) FROM expenses") == 8
    assert _scalar("SELECT COUNT(DISTINCT user_id) FROM expenses") == 1


def test_seed_only_once(tmp_db):
    db.init_db()
    db.seed_db()
    db.seed_db()
    assert _scalar("SELECT COUNT(*) FROM users") == 1
    assert _scalar("SELECT COUNT(*) FROM expenses") == 8


def test_seed_categories(tmp_db):
    db.init_db()
    db.seed_db()
    conn = db.get_db()
    cats = {r[0] for r in conn.execute("SELECT category FROM expenses")}
    conn.close()
    assert cats == set(db.CATEGORIES)


def test_seed_dates_valid(tmp_db):
    db.init_db()
    db.seed_db()
    today = date.today()
    conn = db.get_db()
    dates = [r[0] for r in conn.execute("SELECT date FROM expenses")]
    conn.close()
    for value in dates:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
        parsed = date.fromisoformat(value)
        assert (parsed.year, parsed.month) == (today.year, today.month)


def test_password_hashed(tmp_db):
    db.init_db()
    db.seed_db()
    stored = _scalar("SELECT password_hash FROM users")
    assert stored != "demo123"
    assert check_password_hash(stored, "demo123")


def test_unique_email(tmp_db):
    db.init_db()
    db.seed_db()
    conn = db.get_db()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                ("Other", "demo@spendly.com", "x"),
            )
    finally:
        conn.close()


def test_fk_enforced(tmp_db):
    db.init_db()
    conn = db.get_db()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO expenses (user_id, amount, category, date) "
                "VALUES (?, ?, ?, ?)",
                (9999, 1.0, "Food", "2026-01-01"),
            )
    finally:
        conn.close()


def test_create_user_stores_hashed_password(tmp_db):
    db.init_db()
    user_id = db.create_user("Asha", "asha@example.com", "secret123")
    assert isinstance(user_id, int)
    stored = _scalar("SELECT password_hash FROM users WHERE id = ?", (user_id,))
    assert stored != "secret123"
    assert check_password_hash(stored, "secret123")


def test_create_user_normalizes_email(tmp_db):
    db.init_db()
    db.create_user("Asha", "  Asha@Example.COM ", "secret123")
    assert _scalar("SELECT email FROM users") == "asha@example.com"


def test_create_user_duplicate_email_raises(tmp_db):
    db.init_db()
    db.seed_db()
    with pytest.raises(sqlite3.IntegrityError):
        db.create_user("Other", "demo@spendly.com", "secret123")
    with pytest.raises(sqlite3.IntegrityError):
        db.create_user("Other", "DEMO@spendly.com", "secret123")
    assert _scalar("SELECT COUNT(*) FROM users") == 1


def test_get_user_by_email(tmp_db):
    db.init_db()
    db.seed_db()
    assert db.get_user_by_email("demo@spendly.com")["name"] == "Demo User"
    assert db.get_user_by_email(" DEMO@Spendly.com ")["email"] == "demo@spendly.com"
    assert db.get_user_by_email("nobody@example.com") is None
