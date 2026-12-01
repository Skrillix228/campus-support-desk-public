from secrets import token_hex

from sqlalchemy import case, literal, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.engine import Engine

from app.auth.security import password_hasher
from app.db.models import User, UserRole


def ensure_desktop_admin(engine: Engine, password: str) -> str | None:
    """Provision a single local administrator without promoting an existing student."""
    suffix = token_hex(6)
    admin_exists = select(User.id).where(User.role == UserRole.ADMIN).exists()
    username_taken = select(User.id).where(User.username == "admin").exists()
    values = select(
        case((username_taken, f"admin-{suffix}"), else_="admin"),
        literal(f"unidesk-admin-{suffix}@example.com"),
        literal(password_hasher.hash(password)),
        literal(UserRole.ADMIN.value),
    ).where(~admin_exists)
    statement = insert(User).from_select(
        ["username", "email", "password_hash", "role"], values
    ).returning(User.username)
    # The absence check is part of the SQLite write, so concurrent starts cannot
    # create two administrators. A failure rolls back the entire statement.
    with engine.begin() as connection:
        return connection.scalar(statement)
