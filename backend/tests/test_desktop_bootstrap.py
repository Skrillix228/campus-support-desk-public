from pathlib import Path
from secrets import token_urlsafe

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.bootstrap import ensure_desktop_admin
from app.auth.schemas import RegisterRequest
from app.auth.accounts import create_user
from app.auth.security import verify_password
from app.db.database import create_database_engine
from app.db.models import User, UserRole
from app.main import create_app
from importlib.util import module_from_spec, spec_from_file_location

spec = spec_from_file_location("test_sidecar", Path(__file__).parents[1] / "packaging/unidesk_backend.py")
assert spec and spec.loader
unidesk_backend = module_from_spec(spec)
spec.loader.exec_module(unidesk_backend)
unidesk_backend.RESOURCES = Path(__file__).parents[1]


def test_fresh_desktop_database_has_one_admin(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("UNIDESK_DB_PATH", str(tmp_path / "support_tickets.db"))
    unidesk_backend.prepare_database(tmp_path)
    engine = create_database_engine()
    password = "Aa1!" + token_urlsafe(24)
    try:
        assert ensure_desktop_admin(engine, password) == "admin"
        assert ensure_desktop_admin(engine, "Aa1!" + token_urlsafe(24)) is None
        with Session(engine) as db:
            admin, = db.scalars(select(User).where(User.role == UserRole.ADMIN))
            assert admin.password_hash.startswith("$argon2id$")
            assert verify_password(password, admin.password_hash)
        with TestClient(create_app(), base_url="http://localhost") as client:
            login = client.post("/api/auth/login", json={"username": "admin", "password": password})
            assert login.status_code == 200
            headers = {"Authorization": "Bearer " + login.json()["access_token"]}
            assert client.get("/api/auth/me", headers=headers).json()["role"] == "admin"
            assert client.get("/api/admin/ping", headers=headers).status_code == 200
    finally:
        engine.dispose()


def test_existing_student_named_admin_is_not_promoted(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("UNIDESK_DB_PATH", str(tmp_path / "support_tickets.db"))
    unidesk_backend.prepare_database(tmp_path)
    engine = create_database_engine()
    student_password = "Aa1!" + token_urlsafe(24)
    try:
        with Session(engine) as db:
            user = create_user(db, RegisterRequest(
                username="admin", email="student-admin@example.com", password=student_password
            ), UserRole.STUDENT)
            assert user is not None
        username = ensure_desktop_admin(engine, "Aa1!" + token_urlsafe(24))
        assert username is not None and username.startswith("admin-")
        assert ensure_desktop_admin(engine, "Aa1!" + token_urlsafe(24)) is None
        with TestClient(create_app(), base_url="http://localhost") as client:
            login = client.post("/api/auth/login", json={"username": "admin", "password": student_password})
            assert login.status_code == 200
            headers = {"Authorization": "Bearer " + login.json()["access_token"]}
            assert client.get("/api/auth/me", headers=headers).json()["role"] == "student"
            assert client.get("/api/admin/ping", headers=headers).status_code == 403
    finally:
        engine.dispose()
