from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.database import create_database_engine
from app.db.models import Ticket, TicketMessage, TicketStatus, User, UserRole

TEST_HASH = "test-fixture-password-hash"


@pytest.fixture
def migrated_database(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setenv("UNIDESK_DB_PATH", str(path))
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    return config


@pytest.fixture
def db(migrated_database):
    engine = create_database_engine()
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


@pytest.fixture
def student(db):
    user = User(username="student", email="student@example.test", password_hash=TEST_HASH)
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def ticket(db, student):
    record = Ticket(owner=student, subject="Account", description="Unable to sign in")
    db.add(record)
    db.flush()
    return record


def test_create_user(db, student):
    db.refresh(student)
    assert student.role is UserRole.STUDENT
    assert student.is_active is True
    assert student.password_hash == TEST_HASH
    assert student.created_at is not None


def test_create_ticket(db, student, ticket):
    assert ticket.owner_id == student.id
    assert student.tickets == [ticket]
    assert ticket.status is TicketStatus.OPEN
    assert ticket.created_at == ticket.updated_at


def test_message_relationships_and_persistence(db, student, ticket):
    admin = User(username="admin", email="admin@example.test", password_hash=TEST_HASH,
                 role=UserRole.ADMIN)
    message = TicketMessage(ticket=ticket, author=admin, body="We are checking this.")
    db.add(message)
    db.flush()
    message_id = message.id
    student_id = student.id
    db.commit()
    db.close()
    db.get_bind().dispose()

    reopened = create_database_engine()
    try:
        with Session(reopened) as session:
            saved = session.get(TicketMessage, message_id)
            assert saved is not None
            assert saved.body == "We are checking this."
            assert saved.created_at is not None
            assert saved.ticket.owner.id == student_id
            assert saved.ticket.messages == [saved]
            assert saved.author.role is UserRole.ADMIN
            assert saved.author.messages == [saved]
    finally:
        reopened.dispose()


@pytest.mark.parametrize("field", ["username", "email"])
def test_duplicate_user_rejected(db, student, field):
    values = {"username": "other", "email": "other@example.test"}
    values[field] = getattr(student, field)
    db.add(User(**values, password_hash=TEST_HASH))
    with pytest.raises(IntegrityError, match="UNIQUE constraint failed"):
        db.flush()


@pytest.mark.parametrize("missing_relation", ["owner", "author", "ticket"])
def test_foreign_key_constraints(db, student, ticket, missing_relation):
    missing_id = uuid4()
    if missing_relation == "owner":
        invalid = Ticket(owner_id=missing_id, subject="Invalid", description="Missing owner")
    elif missing_relation == "author":
        invalid = TicketMessage(ticket=ticket, author_id=missing_id, body="Missing author")
    else:
        invalid = TicketMessage(ticket_id=missing_id, author=student, body="Missing ticket")
    db.add(invalid)
    with pytest.raises(IntegrityError, match="FOREIGN KEY constraint failed"):
        db.flush()


@pytest.mark.parametrize(
    "statement",
    ["UPDATE users SET role = 'unknown'", "UPDATE tickets SET status = 'unknown'"],
)
def test_database_rejects_unknown_enum(db, ticket, statement):
    with pytest.raises(IntegrityError, match="CHECK constraint failed"):
        db.execute(text(statement))


def test_migration_matches_models_and_can_be_reapplied(migrated_database):
    command.check(migrated_database)
    command.downgrade(migrated_database, "base")
    engine = create_database_engine()
    try:
        assert not {"users", "tickets", "ticket_messages"}.intersection(inspect(engine).get_table_names())
        command.upgrade(migrated_database, "head")
        assert {"users", "tickets", "ticket_messages"} <= set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
