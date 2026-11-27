from alembic import context

from app.persistence.db import get_engine
from app.persistence.models import Base

target_metadata = Base.metadata


def run_migrations_online() -> None:
    # Permet aux tests de fournir leur propre connexion via config.attributes.
    connection = context.config.attributes.get("connection")
    if connection is not None:
        context.configure(connection=connection, target_metadata=target_metadata,
                          render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    with get_engine().connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
