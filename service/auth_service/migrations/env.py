from alembic import context
from sqlalchemy import text

from app.core.database import Base, engine
from app.model import RefreshSessionModel, UserModel  # noqa: F401  registers the tables

SCHEMA = Base.metadata.schema

with engine.connect() as connection:
    connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))
    connection.commit()
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        # Each service keeps its own migration history and never touches other schemas
        version_table_schema=SCHEMA,
        include_schemas=True,
        include_name=lambda name, type_, _: type_ != "schema" or name == SCHEMA,
    )
    with context.begin_transaction():
        context.run_migrations()
