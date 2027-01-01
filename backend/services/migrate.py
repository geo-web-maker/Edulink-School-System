"""Bring the database up to date when the API starts (Postgres).

1. If the database records an Alembic version that is behind, run the migrations.
2. Check what is really there and add any missing table, column or index.
   Databases first built with create_all have no version record, and create_all
   never adds a column to a table that already exists.
3. Record the newest version, so later migrations run normally.

Nothing is dropped. An advisory lock makes sure only one process does this, and
a failure stops startup so the host keeps the previous release running.
"""
from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Boolean, Float, Integer, Numeric, inspect, text
from sqlmodel import SQLModel

from .. import models  # noqa: F401 - registers every table on SQLModel.metadata

log = logging.getLogger("uvicorn.error")

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
LOCK_KEY = 72_014_008  # any constant; shared by all processes of this app
PAGES = ("dashboard", "analytics", "students", "teachers", "attendance", "timetable",
         "bursar", "discipline", "communications", "submissions", "settings", "staff")


def _config() -> Config:
    config = Config(str(ALEMBIC_INI))
    config.attributes["from_app"] = True  # keep the server's logging as it is
    return config


def _current(engine) -> set[str]:
    with engine.connect() as connection:
        return set(MigrationContext.configure(connection).get_current_heads())


def _default_sql(column) -> str:
    """Value that existing rows get when a column is added."""
    default = column.default.arg if column.default is not None and column.default.is_scalar else None
    if default is None:
        if isinstance(column.type, Boolean):
            default = False
        elif isinstance(column.type, (Integer, Float, Numeric)):
            default = 0
        else:
            default = ""
    if isinstance(default, bool):
        return "TRUE" if default else "FALSE"
    if isinstance(default, (int, float)):
        return str(default)
    return "'" + str(default).replace("'", "''") + "'"


def _add_missing_columns(engine) -> set[tuple[str, str]]:
    inspector = inspect(engine)
    quote = engine.dialect.identifier_preparer.quote
    added: set[tuple[str, str]] = set()
    with engine.begin() as connection:
        for table in SQLModel.metadata.sorted_tables:
            have = {column["name"] for column in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in have:
                    continue
                sql = (f"ALTER TABLE {quote(table.name)} ADD COLUMN {quote(column.name)} "
                       f"{column.type.compile(engine.dialect)}")
                if not column.nullable:
                    sql += f" NOT NULL DEFAULT {_default_sql(column)}"
                connection.execute(text(sql))
                added.add((table.name, column.name))
    return added


def _backfill(engine, added: set[tuple[str, str]]) -> None:
    """The data changes the older migrations made alongside their new columns."""
    teacher_columns = {column["name"] for column in inspect(engine).get_columns("teacher")}
    with engine.begin() as connection:
        if "role" in teacher_columns:  # left over from before migration 0002
            if ("teacher", "is_admin") in added:
                connection.execute(text("UPDATE teacher SET is_admin = (role = 'admin'), "
                                        "can_teach = (role = 'teacher')"))
            if engine.dialect.name == "postgresql":  # new rows no longer supply it
                connection.execute(text("ALTER TABLE teacher ALTER COLUMN role DROP NOT NULL"))
        connection.execute(text("UPDATE school SET plan = 'basic_trial' WHERE plan = 'free' OR plan = ''"))
        connection.execute(text("UPDATE school SET plan = 'standard' WHERE plan = 'paid'"))
        if ("teacher", "is_owner") not in added:
            return
        # As in migration 0005: the oldest active admin of each school owns it,
        # other admins can view.
        connection.execute(text("UPDATE teacher SET is_staff = TRUE WHERE is_admin IS TRUE"))
        admins = connection.execute(text(
            "SELECT id, school_id FROM teacher WHERE is_admin IS TRUE AND active IS TRUE ORDER BY school_id, id")).all()
        owners: dict[int, int] = {}
        for teacher_id, school_id in admins:
            level = "view"
            if school_id not in owners:
                owners[school_id] = teacher_id
                level = "edit"
                connection.execute(text("UPDATE teacher SET is_owner = TRUE WHERE id = :id"), {"id": teacher_id})
            for page in PAGES:
                values = {"school_id": school_id, "teacher_id": teacher_id, "page": page, "level": level}
                if not connection.execute(text(
                        "SELECT 1 FROM staffpageaccess WHERE school_id = :school_id "
                        "AND teacher_id = :teacher_id AND page = :page"), values).first():
                    connection.execute(text(
                        "INSERT INTO staffpageaccess (school_id, teacher_id, page, level) "
                        "VALUES (:school_id, :teacher_id, :page, :level)"), values)


def _add_missing_indexes(engine, script: ScriptDirectory) -> None:
    statements = []
    for revision in script.walk_revisions():
        for name, table, columns in getattr(revision.module, "_INDEXES", ()):
            statements.append(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({columns})")
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
    for table in SQLModel.metadata.sorted_tables:
        for index in table.indexes:
            try:
                index.create(engine, checkfirst=True)
            except Exception as error:  # e.g. duplicates under a unique index
                log.warning("Could not create index %s: %s", index.name, type(error).__name__)


def _apply(engine, config: Config) -> str:
    script = ScriptDirectory.from_config(config)
    heads = set(script.get_heads())
    current = _current(engine)
    existing = set(inspect(engine).get_table_names())
    changed = False
    # The database can name a revision this code has no file for (it was once
    # migrated by other code). Alembic cannot upgrade or stamp from that.
    unknown = current - {revision.revision for revision in script.walk_revisions()}
    if unknown:
        log.warning("Database records unknown migration %s; checking the schema and replacing it",
                    ", ".join(sorted(unknown)))

    if not unknown and current != heads and (current or not existing - {"alembic_version"}):
        log.info("Migrating database from %s to %s", ", ".join(current) or "empty", ", ".join(heads))
        try:
            command.upgrade(config, "head")
            changed = True
        except Exception:
            # Typically a table that create_all had already made. The check
            # below fills in whatever is still absent.
            log.exception("Migrations did not complete; repairing the schema instead")

    existing = set(inspect(engine).get_table_names())
    missing = sorted(set(SQLModel.metadata.tables) - existing)
    if missing:
        log.warning("Creating missing tables: %s", ", ".join(missing))
        SQLModel.metadata.create_all(engine, checkfirst=True)
    added = _add_missing_columns(engine)
    if added:
        log.warning("Added missing columns: %s", ", ".join(sorted(f"{t}.{c}" for t, c in added)))

    versioned = _current(engine) == heads
    if added or missing or not versioned:
        _backfill(engine, added)
        _add_missing_indexes(engine, script)
        changed = True
    if not versioned:
        command.stamp(config, "head", **({"purge": True} if unknown else {}))
    log.info("Database schema %s", "updated" if changed else "is up to date")
    return "updated" if changed else "up to date"


def ensure_schema(engine) -> str:
    config = _config()
    if engine.dialect.name != "postgresql":
        return _apply(engine, config)
    # A transaction-level lock also works through Neon's connection pooler.
    with engine.connect() as lock, lock.begin():
        lock.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_KEY})
        return _apply(engine, config)
