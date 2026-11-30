from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db.models import User, UserRole
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("UNIDESK_DB_PATH", str(tmp_path / "tickets.db"))
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    with TestClient(app, base_url="http://127.0.0.1:8000") as api:
        yield api


@pytest.fixture
def login(client):
    def create_account(username, role=UserRole.STUDENT):
        credentials = {"username": username, "password": "Aa1" + token_urlsafe(24)}
        registration = client.post(
            "/api/auth/register", json={**credentials, "email": f"{username}@example.com"}
        )
        assert registration.status_code == 201
        if role == UserRole.ADMIN:
            with Session(app.state.database_engine) as db:
                db.execute(update(User).where(User.username == username).values(role=role))
                db.commit()
        response = client.post("/api/auth/login", json=credentials)
        assert response.status_code == 200
        return registration.json()["id"], {"Authorization": f"Bearer {response.json()['access_token']}"}

    return create_account


def create_ticket(client, headers):
    response = client.post(
        "/api/tickets", headers=headers, json={"subject": " Network ", "description": "Lost Wi-Fi"}
    )
    assert response.status_code == 201
    return response.json()


def test_creation_and_student_listing_are_owner_scoped(client, login):
    student_id, student = login("student-a")
    _, other = login("student-b")
    ticket = create_ticket(client, student)
    other_ticket = create_ticket(client, other)
    assert ticket["owner_id"] == student_id
    assert ticket["status"] == "open"
    assert ticket["subject"] == "Network"
    for headers, expected in [(student, ticket), (other, other_ticket)]:
        response = client.get("/api/tickets", headers=headers)
        assert response.status_code == 200
        assert response.json() == [expected]


def test_admin_can_list_all_tickets(client, login):
    _, student_a = login("student-a")
    _, student_b = login("student-b")
    _, admin = login("support-admin", UserRole.ADMIN)
    tickets = [create_ticket(client, headers) for headers in (student_a, student_b)]
    response = client.get("/api/tickets", headers=admin)
    assert response.status_code == 200
    assert {item["id"] for item in response.json()} == {item["id"] for item in tickets}


def test_message_requires_owner_or_admin(client, login):
    owner_id, owner = login("student-a")
    _, other = login("student-b")
    admin_id, admin = login("support-admin", UserRole.ADMIN)
    ticket = create_ticket(client, owner)
    url = f"/api/tickets/{ticket['id']}/messages"
    body = {"body": " Please check. "}
    sent = []
    for headers, author_id in [(owner, owner_id), (admin, admin_id)]:
        response = client.post(url, headers=headers, json=body)
        assert response.status_code == 201
        assert response.json()["author_id"] == author_id
        assert response.json()["ticket_id"] == ticket["id"]
        assert response.json()["body"] == "Please check."
        sent.append(response.json())
    response = client.post(url, headers=other, json=body)
    missing = client.post(f"/api/tickets/{uuid4()}/messages", headers=other, json=body)
    assert response.status_code == missing.status_code == 404
    assert response.json() == missing.json()
    detail_url = f"/api/tickets/{ticket['id']}"
    for headers in (owner, admin):
        detail = client.get(detail_url, headers=headers)
        assert detail.status_code == 200
        assert detail.json()["messages"] == sorted(
            sent, key=lambda message: (message["created_at"], message["id"])
        )
    assert client.get(detail_url, headers=other).status_code == 404


def test_ticket_and_message_validate_input(client, login):
    _, student = login("student-a")
    for invalid in [{"owner_id": str(uuid4())}, {"subject": " "}, {"subject": "x" * 201}]:
        response = client.post(
            "/api/tickets", headers=student,
            json={"subject": "Network", "description": "Lost Wi-Fi", **invalid},
        )
        assert response.status_code == 422
    ticket = create_ticket(client, student)
    url = f"/api/tickets/{ticket['id']}/messages"
    for payload in [{"body": " "}, {"body": "text", "author_id": str(uuid4())}]:
        assert client.post(url, headers=student, json=payload).status_code == 422


def test_ticket_routes_require_authentication(client):
    responses = [
        client.get("/api/tickets"),
        client.get(f"/api/tickets/{uuid4()}"),
        client.post("/api/tickets", json={"subject": "Network", "description": "Lost Wi-Fi"}),
        client.post(f"/api/tickets/{uuid4()}/messages", json={"body": "Please check"}),
        client.patch(f"/api/admin/tickets/{uuid4()}/status", json={"status": "closed"}),
    ]
    assert all(response.status_code == 401 for response in responses)
    assert all(response.headers["www-authenticate"] == "Bearer" for response in responses)


def test_bola_ticket_detail_is_limited_to_owner_and_admin(client, login):
    _, owner = login("student-a")
    _, other = login("student-b")
    _, admin = login("support-admin", UserRole.ADMIN)
    ticket = create_ticket(client, owner)
    url = f"/api/tickets/{ticket['id']}"
    denied = client.get(url, headers=other)
    missing = client.get(f"/api/tickets/{uuid4()}", headers=other)
    assert denied.status_code == missing.status_code == 404
    assert denied.json() == missing.json() == {"detail": "Ticket not found"}
    for headers in (owner, admin):
        response = client.get(url, headers=headers)
        assert response.status_code == 200
        assert response.json() == {**ticket, "messages": []}
    assert client.get(f"/api/tickets/{uuid4()}", headers=admin).status_code == 404


def test_bfla_only_admin_can_change_status(client, login):
    _, owner = login("student-a")
    _, other = login("student-b")
    _, admin = login("support-admin", UserRole.ADMIN)
    ticket = create_ticket(client, owner)
    detail_url = f"/api/tickets/{ticket['id']}"
    status_url = f"/api/admin/tickets/{ticket['id']}/status"
    payload = {"status": "resolved"}
    for headers in (owner, other):
        response = client.patch(status_url, headers=headers, json=payload)
        assert response.status_code == 403
        assert client.get(detail_url, headers=owner).json()["status"] == "open"
    assert client.patch(status_url, json=payload).status_code == 401
    assert client.get(detail_url, headers=owner).json()["status"] == "open"

    response = client.patch(status_url, headers=admin, json=payload)
    assert response.status_code == 200
    assert response.json()["status"] == "resolved"
    assert response.json()["owner_id"] == ticket["owner_id"]
    assert client.get(detail_url, headers=owner).json() == {**response.json(), "messages": []}
    missing = client.patch(f"/api/admin/tickets/{uuid4()}/status", headers=admin, json=payload)
    assert missing.status_code == 404


def test_status_update_rejects_invalid_status_and_extra_fields(client, login):
    _, owner = login("student-a")
    _, admin = login("support-admin", UserRole.ADMIN)
    ticket = create_ticket(client, owner)
    url = f"/api/admin/tickets/{ticket['id']}/status"
    for payload in (
        {"status": "invalid"},
        {"status": "closed", "owner_id": str(uuid4())},
        {"status": "closed", "subject": "Modified"},
    ):
        assert client.patch(url, headers=admin, json=payload).status_code == 422
    assert client.get(f"/api/tickets/{ticket['id']}", headers=owner).json() == {**ticket, "messages": []}
