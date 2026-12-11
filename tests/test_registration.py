import sqlite3

import pytest
from werkzeug.security import check_password_hash

from database import db

DUPLICATE_MSG = "An account with that email already exists"
VALID = {"name": "Asha Rao", "email": "asha@example.com", "password": "secret123"}


def _user_count():
    conn = db.get_db()
    try:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    finally:
        conn.close()


def test_get_register_form(client):
    response = client.get("/register")
    assert response.status_code == 200
    assert b'action="/register"' in response.data
    assert b'minlength="8"' in response.data


def test_valid_registration_redirects_to_login(client):
    before = _user_count()
    response = client.post("/register", data=VALID)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert _user_count() == before + 1
    user = db.get_user_by_email(VALID["email"])
    assert user["name"] == VALID["name"]
    assert user["password_hash"] != VALID["password"]
    assert check_password_hash(user["password_hash"], VALID["password"])


def test_email_is_trimmed_and_lowercased(client):
    data = {**VALID, "email": "  New@Example.COM "}
    assert client.post("/register", data=data).status_code == 302
    assert db.get_user_by_email("new@example.com") is not None


@pytest.mark.parametrize("email", ["demo@spendly.com", "DEMO@spendly.com"])
def test_duplicate_email_rejected(client, email):
    before = _user_count()
    response = client.post("/register", data={**VALID, "email": email})
    assert response.status_code == 200
    assert DUPLICATE_MSG.encode() in response.data
    assert _user_count() == before


def test_short_password_rejected(client):
    before = _user_count()
    response = client.post("/register", data={**VALID, "password": "1234567"})
    assert response.status_code == 200
    assert b"at least 8 characters" in response.data
    assert _user_count() == before


@pytest.mark.parametrize(
    "field, value",
    [
        ("name", ""),
        ("name", "   "),
        ("email", ""),
        ("password", ""),
        ("email", "a"),
        ("email", "@x.com"),
        ("email", "a@"),
        ("email", "a@@b.com"),
    ],
)
def test_invalid_input_rejected(client, field, value):
    before = _user_count()
    response = client.post("/register", data={**VALID, field: value})
    assert response.status_code == 200
    assert b'class="auth-error"' in response.data
    assert _user_count() == before


def test_failed_submit_prefills_name_and_email_but_not_password(client):
    response = client.post("/register", data={**VALID, "password": "short"})
    html = response.data.decode()
    assert 'value="Asha Rao"' in html
    assert 'value="asha@example.com"' in html
    assert "short" not in html.replace("at least 8 characters", "")


def test_integrity_error_race_shows_duplicate_message(client, monkeypatch):
    import app as app_module

    def _raise(*args, **kwargs):
        raise sqlite3.IntegrityError

    monkeypatch.setattr(app_module, "get_user_by_email", lambda email: None)
    monkeypatch.setattr(app_module, "create_user", _raise)
    response = client.post("/register", data=VALID)
    assert response.status_code == 200
    assert DUPLICATE_MSG.encode() in response.data
