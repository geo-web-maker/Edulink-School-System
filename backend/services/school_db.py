"""One database per school, with a central database for the platform.

A session picks the database for each statement: platform tables go to the
central database, everything else to the database of the school the request is
about. A school with no saved connection string was enrolled before the split and
stays in the central database. A saved connection that fails is an error; it
never falls back to the central one.
"""
from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import HTTPException
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.sql.util import find_tables
from sqlmodel import Session, SQLModel, create_engine, select

from .. import models  # noqa: F401 - registers every table
from ..models import School, SchoolDatabase
from .signing_keys import SigningKeyError, _master_key, decrypt_secret_bundle, encrypt_secret_bundle

log = logging.getLogger("uvicorn.error")

CENTRAL_TABLES = frozenset(model.__tablename__ for model in (
    models.School, models.SchoolDomain, models.SchoolSigningKey, models.MobileBuild,
    models.WebBundleRelease, models.SuperadminAccount, models.DatabaseRegistry,
    models.SchoolProfile, models.SchoolDatabase, models.SystemEvent, models.RequestStat,
    models.Heartbeat, models.SchoolActivity, models.DeviceSyncStatus, models.GradingPreset,
    models.PlatformSetting, models.SchoolFeature, models.Invoice, models.SubscriptionPayment,
    models.ScheduledPayment, models.SupportMessage, models.SubscriptionNoticeLog,
    models.ImpersonationAction,
))
# Login codes belong to the school, except the superadmin's, which has none.
_OTP_TABLE = models.OTPStore.__tablename__

_engines: dict[int, tuple[str, object]] = {}
_lock = threading.Lock()  # guards _locks only
_locks: dict[int, threading.Lock] = {}  # one per school: a slow one holds up no other


def _tables(mapper, clause) -> set[str]:
    if mapper is not None:
        return {inspect(mapper).local_table.name}
    if clause is None:
        return set()
    return {table.name for table in find_tables(clause, include_crud=True, include_joins=True)}


class RoutedSession(Session):
    """A Session whose school tables live in the current school's database."""

    def __init__(self, central, **kwargs):
        super().__init__(central, **kwargs)
        self.central = central

    def school_id(self):
        if self.info.get("school_id") is not None:
            return int(self.info["school_id"])
        request = self.info.get("request")
        if request is None:
            return None
        # The signed token wins; a path parameter only counts for superadmin
        # and public requests, which carry no school of their own.
        for value in (getattr(request.state, "school_id", None),
                      getattr(request.state, "resolved_school_id", None),
                      request.path_params.get("school_id")):
            if value is not None:
                return int(value)
        return None

    def get_bind(self, mapper=None, clause=None, **kwargs):
        tables = _tables(mapper, clause)
        if not tables or tables <= CENTRAL_TABLES:
            return self.central
        school_id = self.school_id()
        if school_id is None:
            if tables == {_OTP_TABLE} or not self._any_split():
                return self.central
            raise RuntimeError(f"No school selected for {', '.join(sorted(tables))}")
        return self._engine(school_id) or self.central

    def _any_split(self) -> bool:
        with Session(self.central) as db:
            return db.exec(select(SchoolDatabase.id)).first() is not None

    def _engine(self, school_id: int):
        known = self.info.setdefault("engines", {})
        if school_id not in known:
            with Session(self.central) as db:
                row = db.exec(select(SchoolDatabase).where(SchoolDatabase.school_id == school_id)).first()
            known[school_id] = engine_for(row) if row else None
        return known[school_id]


def _connect(url: str):
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True, pool_size=2, max_overflow=5,
                         connect_args={"connect_timeout": 10})


def engine_for(row: SchoolDatabase):
    """Cached engine for a saved connection, its tables brought up to date once."""
    with _lock:
        lock = _locks.setdefault(row.school_id, threading.Lock())
    with lock:
        cached = _engines.get(row.school_id)
        if cached and cached[0] == row.encrypted_url:
            return cached[1]
        url = decrypt_secret_bundle(row.school_id, row.encrypted_url)["url"]
        engine = _connect(url)
        try:
            prepare_schema(engine)
        except Exception:
            engine.dispose()
            raise
        if cached:
            cached[1].dispose()
        _engines[row.school_id] = (row.encrypted_url, engine)
        return engine


def prepare_schema(engine) -> None:
    """Create or extend a school database. Nothing is dropped except one link
    to grading presets, which live in the central database."""
    from .migrate import ALEMBIC_INI, _add_missing_columns, _add_missing_indexes

    with engine.connect() as lock, lock.begin():
        if engine.dialect.name == "postgresql":
            lock.execute(text("SELECT pg_advisory_xact_lock(72014009)"))
        SQLModel.metadata.create_all(engine, checkfirst=True)
        _add_missing_columns(engine)
        _add_missing_indexes(engine, ScriptDirectory.from_config(Config(str(Path(ALEMBIC_INI)))))
        if engine.dialect.name == "postgresql":
            with engine.begin() as connection:
                connection.execute(text(
                    "ALTER TABLE gradingprofile DROP CONSTRAINT IF EXISTS gradingprofile_preset_id_fkey"))


def normalize_url(url: str) -> str:
    url = url.strip()
    return "postgresql://" + url[len("postgres://"):] if url.startswith("postgres://") else url


def identity(url: str) -> str:
    """Which database a string points at, ignoring credentials and pooling."""
    parsed = make_url(url)
    host = (parsed.host or "").lower().replace("-pooler.", ".")
    return f"{host}:{parsed.port or 5432}/{parsed.database or ''}"


def check_connection(db: Session, url: str, *, school_id: int | None = None) -> str:
    """Return the cleaned-up string, or raise with a message that never includes it.

    A new school needs an empty database. An existing school may only be pointed
    at a database that already holds that school and no other.
    """
    url = normalize_url(url)
    central = db.get_bind()
    try:
        _master_key()
    except SigningKeyError as error:
        raise HTTPException(status_code=503, detail=str(error))
    try:
        where = identity(url)
    except Exception:
        raise HTTPException(status_code=400, detail="That is not a valid connection string")
    allowed = ("postgresql", "sqlite") if central.dialect.name == "sqlite" else ("postgresql",)
    if make_url(url).get_backend_name() not in allowed:
        raise HTTPException(status_code=400, detail="Use a PostgreSQL connection string")
    if where == identity(central.url.render_as_string(hide_password=False)):
        raise HTTPException(status_code=400, detail="That is the central database. Give the school its own.")
    for other in db.exec(select(SchoolDatabase)).all():
        if other.school_id != school_id and other.identity == where:
            raise HTTPException(status_code=400, detail="Another school already uses that database")
    try:
        engine = _connect(url)
        try:
            tables = set(inspect(engine).get_table_names())
            with engine.connect() as connection:
                schools = ([row[0] for row in connection.execute(text("SELECT id FROM school"))]
                           if "school" in tables else [])
                people = any(connection.execute(text(f"SELECT 1 FROM {name} LIMIT 1")).first()
                             for name in ("teacher", "student") if name in tables)
        finally:
            engine.dispose()
    except Exception as error:
        raise HTTPException(status_code=400, detail=f"Could not connect to that database ({type(error).__name__})")
    if school_id is None and (schools or people):
        raise HTTPException(status_code=400, detail="That database already has data. Use an empty one.")
    if school_id is not None and schools != [school_id]:
        raise HTTPException(status_code=400, detail="That database does not hold this school's data")
    return url


def attach(db: Session, school: School, name: str, url: str) -> SchoolDatabase:
    """Save a checked connection, build the tables and copy the school row."""
    name = name.strip()
    clash = db.exec(select(SchoolDatabase).where(SchoolDatabase.name == name,
                                                 SchoolDatabase.school_id != school.id)).first()
    if not name or clash:
        raise HTTPException(status_code=400, detail="Give the database a name no other school uses")
    row = db.exec(select(SchoolDatabase).where(SchoolDatabase.school_id == school.id)).first()
    row = row or SchoolDatabase(school_id=school.id, name=name, encrypted_url="", identity="")
    row.name, row.identity = name, identity(url)
    row.encrypted_url = encrypt_secret_bundle(school.id, {"url": url})
    engine = engine_for(row)
    with Session(engine) as school_db:
        if not school_db.get(School, school.id):
            school_db.add(School(**school.model_dump()))  # school tables point at this row
            school_db.commit()
    db.add(row)
    db.commit()
    db.refresh(row)
    if isinstance(db, Session):
        db.info.pop("engines", None)
    return row


def school_sessions(db: Session):
    """Yield (school_id, session) for the central database, then each school's.

    The central one has school_id None and holds schools enrolled before the
    split. A school database that cannot be reached is logged and skipped.
    """
    central = db.get_bind()
    with Session(central) as session:
        rows = session.exec(select(SchoolDatabase)).all()
        yield None, session
    for row in rows:
        try:
            engine = engine_for(row)
        except Exception as error:
            log.error("School %s database is unreachable: %s", row.school_id, type(error).__name__)
            continue
        with Session(engine) as session:
            yield row.school_id, session


def across_schools(db: Session, query) -> list:
    """Run one query in every database and join the rows."""
    rows = []
    for school_id, session in school_sessions(db):
        try:
            rows.extend(session.exec(query).all())
        except Exception as error:
            if school_id is None:
                raise  # the central database failing is not something to hide
            log.error("School %s database query failed: %s", school_id, type(error).__name__)
    return rows


def open_school_session(central, school_id: int) -> RoutedSession:
    """For background work, which has no request to name the school."""
    session = RoutedSession(central)
    session.info["school_id"] = school_id
    return session


def _saved(central) -> list[SchoolDatabase]:
    with Session(central) as session:
        return list(session.exec(select(SchoolDatabase)).all())


def _probe(row: SchoolDatabase) -> dict:
    """Whether one school database answers, how fast and how big it is."""
    started = time.perf_counter()
    try:
        engine = engine_for(row)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            elapsed = round((time.perf_counter() - started) * 1000)
            size = (connection.execute(text("SELECT pg_database_size(current_database())")).scalar()
                    if engine.dialect.name == "postgresql" else None)
        return {"school_id": row.school_id, "name": row.name, "ok": True, "ms": elapsed, "size": size, "error": ""}
    except Exception as error:  # the message could contain the address
        return {"school_id": row.school_id, "name": row.name, "ok": False, "ms": None, "size": None,
                "error": type(error).__name__}


def database_status(db: Session) -> list[dict]:
    rows = _saved(db.get_bind())
    if not rows:
        return []
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(_probe, rows))


def prepare_all(central) -> None:
    """Bring every school database up to date. A failure is logged and recorded
    for the operator, and the other schools carry on."""
    for status in (_probe(row) for row in _saved(central)):
        if status["ok"]:
            continue
        log.error("School %s database is not ready: %s", status["school_id"], status["error"])
        with Session(central) as session:
            session.add(models.SystemEvent(level="error", source="school_database",
                                           school_id=status["school_id"],
                                           message=f"Database not ready: {status['error']}"))
            session.commit()
