from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session as DatabaseSession, contains_eager

from app.auth.security import token_digest, utc_now
from app.db.models import Session, User, UserRole

bearer = HTTPBearer(auto_error=False)


def get_db(request: Request) -> Iterator[DatabaseSession]:
    with DatabaseSession(request.app.state.database_engine, expire_on_commit=False) as db:
        yield db


Db = Annotated[DatabaseSession, Depends(get_db)]


def unauthorized(detail: str = "Invalid or missing session") -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


def get_current_session(
    db: Db,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Session:
    if credentials is None or len(credentials.credentials) != 43:
        raise unauthorized()
    session = db.scalar(
        select(Session)
        .join(Session.user)
        .options(contains_eager(Session.user))
        .where(
            Session.token_hash == token_digest(credentials.credentials),
            Session.expires_at > utc_now(),
            Session.revoked_at.is_(None),
            User.is_active.is_(True),
        )
    )
    if session is None:
        raise unauthorized()
    return session


CurrentSession = Annotated[Session, Depends(get_current_session)]


def get_current_user(session: CurrentSession) -> User:
    return session.user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: UserRole):
    def check_role(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user

    return check_role
