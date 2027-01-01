"""
Engine + session. One place, imported everywhere else.
Swapping SQLite -> Postgres is just DATABASE_URL -- nothing else
in the codebase should construct a connection.
"""
from fastapi import Request
from sqlmodel import SQLModel, create_engine
from .config import DATABASE_URL
from .services import cache as _cache  # noqa: F401  (registers invalidation in every process)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, echo=False, connect_args=connect_args)


def get_session(request: Request):
    """Platform tables come from DATABASE_URL, school tables from the school's
    own database (services/school_db.py)."""
    from .services.school_db import RoutedSession
    with RoutedSession(engine) as session:
        session.info["request"] = request
        yield session


def create_db_and_tables():
    """
    Dev convenience only. In any environment with Alembic configured
    (see backend/alembic/), migrations own schema changes -- this is
    just here so a fresh SQLite dev DB works with zero setup.
    """
    SQLModel.metadata.create_all(engine)
