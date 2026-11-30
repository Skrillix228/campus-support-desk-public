from datetime import timedelta
from pathlib import Path
from secrets import token_urlsafe

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session as DatabaseSession

from app import create_admin
from app.auth.security import password_hasher, token_digest, utc_now
from app.db.models import Session, User, UserRole
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("UNIDESK_DB_PATH", str(tmp_path / "auth.db"))
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    with TestClient(app, base_url="http://127.0.0.1:8000") as api:
        yield api


@pytest.fixture
def credentials():
    return {"username": "student", "password": "Aa1" + token_urlsafe(24)}


@pytest.fixture
def student(client, credentials):
    response = client.post("/api/auth/register", json={**credentials, "email": "student@example.com"})
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def token(client, student, credentials):
    response = client.post("/api/auth/login", json=credentials)
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["expires_in"] == 43200
    assert response.headers["cache-control"] == "no-store"
    return response.json()["access_token"]


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_student_registration_stores_only_argon2id_hash(student, credentials):
    assert student["role"] == "student"
    assert student["is_active"] is True
    assert "password" not in student
    assert "password_hash" not in student
    with DatabaseSession(app.state.database_engine) as db:
        user = db.scalar(select(User))
        assert user.password_hash.startswith("$argon2id$")
        assert user.password_hash != credentials["password"]
        assert password_hasher.verify(user.password_hash, credentials["password"])


def test_registration_rejects_admin_role(client, credentials):
    response = client.post(
        "/api/auth/register", json={**credentials, "email": "student@example.com", "role": "admin"}
    )
    assert response.status_code == 422
    assert credentials["password"] not in response.text
    with DatabaseSession(app.state.database_engine) as db:
        assert db.scalar(select(User)) is None


@pytest.mark.parametrize("invalid", [{"username": "!"}, {"email": "invalid"}, {"password": "weak"}])
def test_registration_validates_fields_without_echoing_password(client, credentials, invalid):
    data = {**credentials, "email": "student@example.com", **invalid}
    response = client.post("/api/auth/register", json=data)
    assert response.status_code == 422
    assert data["password"] not in response.text


def test_login_and_me_store_only_token_digest(client, student, token):
    response = client.get("/api/auth/me", headers=bearer(token))
    assert response.status_code == 200
    assert response.json() == student
    with DatabaseSession(app.state.database_engine) as db:
        session = db.scalar(select(Session))
        assert session.token_hash == token_digest(token)
        assert session.token_hash != token
        assert session.expires_at - session.created_at == timedelta(hours=12)


def test_failed_login_is_uniform(client, student, credentials):
    wrong = {**credentials, "password": token_urlsafe(24)}
    incorrect = client.post("/api/auth/login", json=wrong)
    missing = client.post("/api/auth/login", json={**wrong, "username": "unknown"})
    assert incorrect.status_code == missing.status_code == 401
    assert incorrect.json() == missing.json()
    assert incorrect.headers["www-authenticate"] == missing.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("headers", [{}, bearer(token_urlsafe(32)), {"Authorization": "Basic eA=="}])
def test_protected_routes_require_valid_bearer(client, headers):
    for method, path in [
        ("GET", "/api/auth/me"), ("GET", "/api/admin/ping"), ("POST", "/api/auth/logout")
    ]:
        response = client.request(method, path, headers=headers)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


def test_expired_token_is_rejected(client, token):
    with DatabaseSession(app.state.database_engine) as db:
        db.execute(update(Session).values(expires_at=utc_now() - timedelta(seconds=1)))
        db.commit()
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_logout_revokes_only_current_session(client, credentials, token):
    second_token = client.post("/api/auth/login", json=credentials).json()["access_token"]
    assert client.post("/api/auth/logout", headers=bearer(token)).status_code == 204
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401
    assert client.get("/api/auth/me", headers=bearer(second_token)).status_code == 200


def test_inactive_user_cannot_use_session_or_login(client, credentials, token):
    with DatabaseSession(app.state.database_engine) as db:
        db.execute(update(User).values(is_active=False))
        db.commit()
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401
    assert client.post("/api/auth/login", json=credentials).status_code == 401


def test_student_cannot_access_admin_ping(client, token):
    assert client.get("/api/admin/ping", headers=bearer(token)).status_code == 403


def test_cli_admin_can_access_ping(client, monkeypatch, credentials):
    admin_credentials = {**credentials, "username": "support-admin"}
    monkeypatch.setattr("sys.argv", [
        "create_admin", "--username", admin_credentials["username"], "--email", "admin@example.com"
    ])
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr(create_admin.getpass, "getpass", lambda _: admin_credentials["password"])
    assert create_admin.main() == 0

    login = client.post("/api/auth/login", json=admin_credentials)
    assert login.status_code == 200
    headers = bearer(login.json()["access_token"])
    assert client.get("/api/admin/ping", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).json()["role"] == UserRole.ADMIN.value

    with DatabaseSession(app.state.database_engine) as db:
        db.execute(update(User).values(role=UserRole.STUDENT))
        db.commit()
    assert client.get("/api/admin/ping", headers=headers).status_code == 403
