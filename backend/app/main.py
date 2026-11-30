from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.auth.routes import admin_router, auth_router
from app.db.database import create_database_engine
from app.tickets.routes import admin_router as admin_tickets_router
from app.tickets.routes import router as tickets_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = create_database_engine()
    app.state.database_engine = engine
    try:
        yield
    finally:
        engine.dispose()


def create_app(*, documentation: bool = True) -> FastAPI:
    app = FastAPI(
        title="Campus Support Desk",
        version="0.1.0",
        lifespan=lifespan,
        openapi_url="/openapi.json" if documentation else None,
    )
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"], www_redirect=False
    )
    app.include_router(auth_router)
    app.include_router(admin_router)
    app.include_router(tickets_router)
    app.include_router(admin_tickets_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
