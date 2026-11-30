from secrets import token_urlsafe

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import select, update

from app.auth.accounts import create_user
from app.auth.dependencies import CurrentSession, CurrentUser, Db, require_roles, unauthorized
from app.auth.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.auth.security import SESSION_LIFETIME, token_digest, utc_now, verify_password
from app.db.models import Session, User, UserRole


class AuthRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError:
                # FastAPI validation errors can echo submitted passwords and extra fields.
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid authentication request"
                ) from None

        return handle


auth_router = APIRouter(prefix="/api/auth", tags=["auth"], route_class=AuthRoute)
admin_router = APIRouter(prefix="/api/admin", tags=["admin"])


@auth_router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(registration: RegisterRequest, db: Db) -> User:
    user = create_user(db, registration, UserRole.STUDENT)
    if user is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username or email already registered")
    return user


@auth_router.post("/login")
def login(credentials: LoginRequest, response: Response, db: Db) -> TokenResponse:
    user = db.execute(
        select(User.id, User.password_hash, User.is_active).where(User.username == credentials.username)
    ).one_or_none()
    db.rollback()
    valid_password = verify_password(
        credentials.password.get_secret_value(), user.password_hash if user else None
    )
    if not valid_password or user is None or not user.is_active:
        raise unauthorized("Invalid username or password")

    token = token_urlsafe(32)
    now = utc_now()
    db.add(Session(
        user_id=user.id, token_hash=token_digest(token), created_at=now,
        expires_at=now + SESSION_LIFETIME,
    ))
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=token, expires_in=int(SESSION_LIFETIME.total_seconds()))


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(session: CurrentSession, db: Db) -> None:
    session_id = session.id
    db.rollback()
    db.execute(
        update(Session)
        .where(Session.id == session_id, Session.revoked_at.is_(None))
        .values(revoked_at=utc_now())
    )
    db.commit()


@auth_router.get("/me", response_model=UserResponse)
def me(user: CurrentUser, response: Response) -> User:
    response.headers["Cache-Control"] = "no-store"
    return user


@admin_router.get("/ping", dependencies=[Depends(require_roles(UserRole.ADMIN))])
def admin_ping() -> dict[str, str]:
    return {"status": "ok"}
