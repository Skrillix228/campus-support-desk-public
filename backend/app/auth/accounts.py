from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.auth.schemas import RegisterRequest
from app.auth.security import password_hasher
from app.db.models import User, UserRole


def create_user(db: Session, registration: RegisterRequest, role: UserRole) -> User | None:
    statement = (
        insert(User)
        .values(
            username=registration.username,
            email=str(registration.email),
            password_hash=password_hasher.hash(registration.password.get_secret_value()),
            role=role,
        )
        .on_conflict_do_nothing()
        .returning(User)
    )
    user = db.scalar(statement)
    db.commit()
    return user
