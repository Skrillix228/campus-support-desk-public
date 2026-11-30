import os
import sqlite3
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, URL

DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[3] / "data" / "support_tickets.db"


def database_path() -> Path:
    configured = os.getenv("UNIDESK_DB_PATH")
    if not configured:
        return DEFAULT_DATABASE_PATH
    path = Path(configured).expanduser()
    if not path.is_absolute():
        raise ValueError("UNIDESK_DB_PATH must be an absolute path")
    return path


def sqlite_url(path: Path) -> URL:
    return URL.create("sqlite+pysqlite", database=str(path))


def create_database_engine(path: Path | None = None) -> Engine:
    db_path = path if path is not None else database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(sqlite_url(db_path), connect_args={"autocommit": False})

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection: sqlite3.Connection, _record: object) -> None:
        autocommit = connection.autocommit
        connection.autocommit = True
        try:
            cursor = connection.execute("PRAGMA foreign_keys=ON")
            cursor.close()
        finally:
            connection.autocommit = autocommit

    return engine
