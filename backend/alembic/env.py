"""
Alembic environment. Picks up DATABASE_URL from the same config module
the app uses (backend/config.py) so there is exactly one source of
truth for the connection string -- never a second one hardcoded here.

First-time setup:
    cd backend
    alembic revision --autogenerate -m "initial schema"
    alembic upgrade head
"""
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root on path

from backend.config import DATABASE_URL  # noqa: E402
from backend.models import *  # noqa: E402,F401,F403  -- registers all tables on SQLModel.metadata
from sqlmodel import SQLModel  # noqa: E402

config = context.config
config.set_main_option("sqlalchemy.url", DATABASE_URL.replace("%", "%%"))  # % is special to configparser

if config.config_file_name is not None and not config.attributes.get("from_app"):
    fileConfig(config.config_file_name)

target_metadata = SQLModel.metadata


def run_migrations_offline():
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = engine_from_config(config.get_section(config.config_ini_section, {}), prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
