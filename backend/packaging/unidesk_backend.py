import argparse
import asyncio
import os
import re
import socket
import sqlite3
import sys
from contextlib import closing
from hmac import compare_digest
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Thread

import uvicorn
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from starlette.datastructures import MutableHeaders
from starlette.responses import PlainTextResponse
from starlette.staticfiles import StaticFiles

from app import create_admin
from app.auth.bootstrap import ensure_desktop_admin
from app.db.database import create_database_engine
from app.main import create_app

RESOURCES = Path(__file__).resolve().parent
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)


class DesktopRequests:
    def __init__(self, app, key: bytes):
        self.app = app
        self.key = key

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        keys = [value for name, value in scope["headers"] if name == b"x-unidesk-desktop"]
        if len(keys) != 1 or not compare_digest(keys[0], self.key):
            await PlainTextResponse("Forbidden", status_code=403)(scope, receive, send)
            return

        async def send_secure(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Content-Security-Policy"] = CSP
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        await self.app(scope, receive, send_secure)


def prepare_database(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "support_tickets.db"
    os.environ["UNIDESK_DB_PATH"] = str(path)
    config = Config(str(RESOURCES / "alembic.ini"))
    revisions = ScriptDirectory.from_config(config)
    if path.exists():
        engine = create_database_engine(path)
        try:
            with engine.connect() as connection:
                current = MigrationContext.configure(connection).get_current_heads()
        finally:
            engine.dispose()
        if set(current) != set(revisions.get_heads()):
            # Refuse an unknown/newer schema before touching it.
            for revision in current:
                revisions.get_revision(revision)
            suffix = "-".join(current) if current else "base"
            backup = data_dir / f"support_tickets.before-{suffix}.sqlite3"
            if not backup.exists():
                with NamedTemporaryFile(dir=data_dir, delete=False) as file:
                    temporary = Path(file.name)
                try:
                    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
                        with closing(sqlite3.connect(temporary)) as target:
                            source.backup(target)
                    temporary.replace(backup)
                finally:
                    temporary.unlink(missing_ok=True)
    command.upgrade(config, "head")


async def serve(ui_dir: Path, key: bytes) -> None:
    app = create_app(documentation=False)
    app.mount("/", StaticFiles(directory=ui_dir, html=True), name="desktop")
    config = uvicorn.Config(
        DesktopRequests(app, key), loop="asyncio", http="h11", ws="none",
        host="127.0.0.1", proxy_headers=False, access_log=False, timeout_graceful_shutdown=4,
    )
    server = uvicorn.Server(config)
    loop = asyncio.get_running_loop()

    def watch_parent() -> None:
        while os.read(sys.stdin.fileno(), 4096):
            pass
        if not loop.is_closed():
            loop.call_soon_threadsafe(setattr, server, "should_exit", True)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        if sys.platform == "win32":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", 0))
        print(f"UNIDESK_PORT={listener.getsockname()[1]}", flush=True)
        Thread(target=watch_parent, daemon=True).start()
        await server.serve(sockets=[listener])


def absolute_path(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        raise argparse.ArgumentTypeError("an absolute path is required")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="UniDesk packaged backend")
    parser.add_argument("--data-dir", required=True, type=absolute_path)
    modes = parser.add_subparsers(dest="mode", required=True)
    server = modes.add_parser("serve")
    server.add_argument("--ui-dir", required=True, type=absolute_path)
    admin = modes.add_parser("create-admin")
    admin.add_argument("--username", required=True)
    admin.add_argument("--email", required=True)
    args = parser.parse_args()
    if args.mode == "create-admin":
        os.environ["UNIDESK_DB_PATH"] = str(args.data_dir / "support_tickets.db")
        if not Path(os.environ["UNIDESK_DB_PATH"]).is_file():
            parser.error("launch UniDesk once to initialize the database")
        return create_admin.main(["--username", args.username, "--email", args.email])

    if not (args.ui_dir / "index.html").is_file():
        parser.error("compiled interface not found")
    key = sys.stdin.buffer.readline(65).rstrip(b"\n")
    if not re.fullmatch(b"[0-9a-f]{64}", key):
        parser.error("missing or invalid desktop startup key on stdin")
    password = sys.stdin.buffer.readline(39).rstrip(b"\n")
    if not re.fullmatch(b"Aa1![A-Za-z0-9_-]{32}", password):
        parser.error("missing or invalid local administrator provisioning input")
    prepare_database(args.data_dir)
    engine = create_database_engine()
    try:
        username = ensure_desktop_admin(engine, password.decode("ascii"))
    finally:
        engine.dispose()
    if username is not None:
        print(f"UNIDESK_ADMIN_CREATED={username}", flush=True)
    asyncio.run(serve(args.ui_dir, key))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
