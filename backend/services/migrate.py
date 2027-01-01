"""Bring the database up to date when the API starts.

* Nothing happens if the database is already at the newest revision and has
  every table.
* Otherwise pending Alembic migrations are run. An advisory lock makes sure
  only one process does it.
* A failure stops startup, so a host such as Render keeps the previous release
  running instead of serving a half-updated one.
"""
from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlmodel import SQLModel

from .. import models  # noqa: F401 - registers every table on SQLModel.metadata

log = logging.getLogger("uvicorn.error")

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
LOCK_KEY = 72_014_008  # any constant; shared by all processes of this app


def _config() -> Config:
    config = Config(str(ALEMBIC_INI))
    config.attributes["from_app"] = True  # keep the server's logging as it is
    return config


def _current(engine) -> set[str]:
    with engine.connect() as connection:
        return set(MigrationContext.configure(connection).get_current_heads())


def _missing_tables(engine) -> list[str]:
    existing = set(inspect(engine).get_table_names())
    return sorted(name for name in SQLModel.metadata.tables if name not in existing)


def _apply(engine, config: Config) -> str:
    current = _current(engine)
    heads = set(ScriptDirectory.from_config(config).get_heads())
    if not current and inspect(engine).get_table_names():
        # Running every migration over existing tables would fail part-way.
        raise RuntimeError(
            "The database has tables but no Alembic version. Record the version it is at with "
            "'alembic stamp <revision>' before starting the app.")
    outcome = "up to date"
    if current != heads:
        log.info("Migrating database from %s to %s", ", ".join(current) or "empty", ", ".join(heads))
        command.upgrade(config, "head")
        outcome = "migrated"
    missing = _missing_tables(engine)
    if missing:
        # The version says current but a table is gone: create only what is absent.
        log.warning("Creating missing tables: %s", ", ".join(missing))
        SQLModel.metadata.create_all(engine, checkfirst=True)
        outcome = "repaired" if outcome == "up to date" else outcome
    return outcome


def ensure_schema(engine) -> str:
    config = _config()
    if engine.dialect.name != "postgresql":
        return _apply(engine, config)
    # A transaction-level lock also works through Neon's connection pooler.
    with engine.connect() as lock, lock.begin():
        lock.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_KEY})
        return _apply(engine, config)
