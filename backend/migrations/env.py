import os

from alembic import context
from sqlalchemy import create_engine

from app.bootstrap.settings import load_settings


def _url() -> str:
    url = context.config.attributes.get("url") or load_settings(os.environ).database_url
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


with create_engine(_url()).connect() as connection:
    context.configure(connection=connection, target_metadata=None)
    with context.begin_transaction():
        context.run_migrations()
