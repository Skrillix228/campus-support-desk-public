from alembic import context

from app.db.database import create_database_engine, database_path, sqlite_url
from app.db.models import Base

if context.is_offline_mode():
    context.configure(
        url=sqlite_url(database_path()),
        target_metadata=Base.metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_database_engine()
    try:
        with engine.begin() as connection:
            context.configure(
                connection=connection, target_metadata=Base.metadata, render_as_batch=True
            )
            context.run_migrations()
    finally:
        engine.dispose()
