"""Encrypted incremental backups to Backblaze B2.

Each database (the central one and one per school) has its own chains: a full
copy, then files holding only the rows added, changed or deleted since the run
before. A new chain starts every BACKUP_FULL_EVERY_HOURS. The app and the
GitHub Actions job write under different prefixes, so neither depends on, or
overwrites, the other.

    <source>/<scope>/<chain>/000000-full.bin, 000001-inc.bin, ..., state.bin
    deleted/school-<id>/<time>.bin        last copy of a deleted school

Everything belonging to a deleted school goes after BACKUP_KEEP_DAYS.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import logging
import secrets
import threading
import time
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache

from sqlalchemy import Date, DateTime, inspect, select, text
from sqlmodel import Session, SQLModel

from .. import config, models
from . import school_db
from .signing_keys import _master_key, decrypt_secret_bundle

log = logging.getLogger("uvicorn.error")

# Short-lived or rebuildable, so not worth keeping.
SKIP_TABLES = frozenset(model.__tablename__ for model in (
    models.OTPStore, models.RequestStat, models.Heartbeat, models.ImpersonationGrant,
    models.IdempotencyRecord, models.ReportJob,
))
MAGIC = b"EDUBK1"
_running = threading.Lock()


class BackupError(RuntimeError):
    pass


# -- Storage ------------------------------------------------------------------

def configured() -> bool:
    return bool(config.B2_ENDPOINT and config.B2_BUCKET and config.B2_KEY_ID
                and config.B2_APPLICATION_KEY and config.KEY_ENCRYPTION_MASTER_KEY)


@lru_cache(maxsize=1)
def _client():
    if not configured():
        raise BackupError("Backups are not configured")
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3", endpoint_url=config.B2_ENDPOINT, region_name=config.B2_REGION,
        aws_access_key_id=config.B2_KEY_ID, aws_secret_access_key=config.B2_APPLICATION_KEY,
        config=Config(signature_version="s3v4", retries={"max_attempts": 3},
                      request_checksum_calculation="when_required",
                      response_checksum_validation="when_required"),
    )


def _put(key: str, value: dict) -> int:
    body = _seal(key, value)
    _client().put_object(Bucket=config.B2_BUCKET, Key=key, Body=body, ContentType="application/octet-stream")
    return len(body)


def _get(key: str) -> dict:
    return _open(key, _client().get_object(Bucket=config.B2_BUCKET, Key=key)["Body"].read())


def list_keys(prefix: str) -> list[str]:
    pages = _client().get_paginator("list_objects_v2").paginate(Bucket=config.B2_BUCKET, Prefix=prefix)
    return sorted(item["Key"] for page in pages for item in page.get("Contents", []))


# -- Encryption ----------------------------------------------------------------

def _cipher():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(hashlib.sha256(b"edulink-backup:v1" + _master_key()).digest())


def _seal(key: str, value: dict) -> bytes:
    nonce = secrets.token_bytes(12)
    clear = gzip.compress(json.dumps(value, separators=(",", ":")).encode())
    # The object name is authenticated, so files cannot be swapped around.
    return MAGIC + nonce + _cipher().encrypt(nonce, clear, key.encode())


def _open(key: str, body: bytes) -> dict:
    if body[:6] != MAGIC:
        raise BackupError(f"{key} is not an EduLink backup")
    return json.loads(gzip.decompress(_cipher().decrypt(body[6:18], body[18:], key.encode())))


# -- Reading and writing rows ---------------------------------------------------

def _encode(value):
    if isinstance(value, datetime):
        return {"$t": "datetime", "v": value.isoformat()}
    if isinstance(value, date):
        return {"$t": "date", "v": value.isoformat()}
    if isinstance(value, (bytes, memoryview)):
        return {"$t": "bytes", "v": base64.b64encode(bytes(value)).decode()}
    if isinstance(value, Decimal):
        return str(value)
    return value


def _decode(column, value):
    if isinstance(value, dict) and set(value) == {"$t", "v"}:
        if value["$t"] == "bytes":
            return base64.b64decode(value["v"])
        if value["$t"] == "datetime" and isinstance(column.type, DateTime):
            return datetime.fromisoformat(value["v"])
        if value["$t"] == "date" and isinstance(column.type, Date):
            return date.fromisoformat(value["v"])
    return value


def _pk(table, row: dict) -> str:
    return json.dumps([row[column.name] for column in table.primary_key.columns])


def read_database(engine, where=None) -> dict[str, dict[str, dict]]:
    """{table: {primary key: row}}, all read at one moment. Changes nothing."""
    options = {"isolation_level": "REPEATABLE READ"} if engine.dialect.name == "postgresql" else {}
    inspector = inspect(engine)
    existing = set(inspector.get_table_names())
    out: dict[str, dict[str, dict]] = {}
    with engine.connect().execution_options(**options) as connection, connection.begin():
        for table in SQLModel.metadata.sorted_tables:
            if table.name in SKIP_TABLES or table.name not in existing:
                continue
            have = {column["name"] for column in inspector.get_columns(table.name)}
            query = select(*[column for column in table.columns if column.name in have])
            if where is not None:
                query = where(table, query)
                if query is None:
                    continue
            rows = {}
            for record in connection.execute(query).mappings():
                row = {name: _encode(value) for name, value in record.items()}
                rows[_pk(table, row)] = row
            if rows:
                out[table.name] = rows
    return out


def _hashes(data) -> dict:
    return {table: {pk: hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()[:24]
                    for pk, row in rows.items()} for table, rows in data.items()}


# -- Backing up -----------------------------------------------------------------

def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y%m%dT%H%M%SZ")


def backup_database(engine, scope: str, source: str, full: bool = False) -> dict:
    now = datetime.utcnow().replace(microsecond=0)
    base = f"{source}/{scope}/"
    chains = sorted({key[len(base):].split("/")[0] for key in list_keys(base)})
    state = None
    if chains and not full:
        started = datetime.strptime(chains[-1], "%Y%m%dT%H%M%SZ")
        state_key = f"{base}{chains[-1]}/state.bin"
        # A chain with no state never finished its first upload: start again.
        if now - started < timedelta(hours=config.BACKUP_FULL_EVERY_HOURS) and list_keys(state_key):
            state = _get(state_key)

    data = read_database(engine)
    hashes = _hashes(data)
    chain = chains[-1] if state else _stamp(now)
    seq = state["seq"] + 1 if state else 0
    before = state["hashes"] if state else {}
    changed = {table: [row for pk, row in rows.items() if before.get(table, {}).get(pk) != hashes[table][pk]]
               for table, rows in data.items()}
    changed = {table: rows for table, rows in changed.items() if rows}
    deleted = {table: [pk for pk in old if pk not in hashes.get(table, {})] for table, old in before.items()}
    deleted = {table: keys for table, keys in deleted.items() if keys}

    count = sum(map(len, changed.values())) + sum(map(len, deleted.values()))
    kind, size = ("inc" if state else "full"), 0
    if state and not count:
        seq = state["seq"]
    else:
        size = _put(f"{base}{chain}/{seq:06d}-{kind}.bin",
                    {"v": 1, "scope": scope, "kind": kind, "seq": seq, "at": now.isoformat(),
                     "rows": changed, "deleted": deleted})
    _put(f"{base}{chain}/state.bin", {"seq": seq, "at": now.isoformat(), "hashes": hashes})
    return {"scope": scope, "kind": kind, "rows": count, "bytes": size}


def scopes(central) -> list[tuple[str, object]]:
    """(scope, how to open it) for the central database and each school's."""
    with Session(central) as session:
        rows = list(session.exec(select_databases()).all())

    def opener(row):
        # A plain connection: a backup must never alter a school's database.
        return lambda: school_db._connect(decrypt_secret_bundle(row.school_id, row.encrypted_url)["url"])

    return [("central", lambda: central)] + [(f"school-{row.school_id}", opener(row)) for row in rows]


def select_databases():
    from sqlmodel import select as model_select
    return model_select(models.SchoolDatabase)


def _record(central, source: str, scope: str, ok: bool, detail: str) -> None:
    """last_run_at is the last success, so a failure leaves it alone."""
    name = f"backup:{source}:{scope}"
    now = datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    with Session(central) as session:
        row = session.get(models.Heartbeat, name) or models.Heartbeat(name=name, last_run_at="")
        row.ok, row.detail = ok, detail[:200]
        if ok:
            row.last_run_at = now
        session.add(row)
        if not ok:
            school_id = int(scope.split("-")[1]) if scope.startswith("school-") else None
            session.add(models.SystemEvent(level="error", source="backup", school_id=school_id,
                                           message=f"Backup of {scope} failed: {detail[:150]}"))
        session.commit()


def _due(central, source: str, scope: str) -> bool:
    with Session(central) as session:
        row = session.get(models.Heartbeat, f"backup:{source}:{scope}")
    if not row or not row.last_run_at:
        return True
    last = datetime.fromisoformat(row.last_run_at.rstrip("Z"))
    return datetime.utcnow() - last >= timedelta(minutes=config.BACKUP_INTERVAL_MINUTES)


def run_all(central, source: str = "app", full: bool = False, only_due: bool = False) -> list[dict]:
    """Back up every database. One failing does not stop the others."""
    if not configured():
        raise BackupError("Backups are not configured")
    if not _running.acquire(blocking=False):
        return []
    try:
        with central.connect() as lock, lock.begin():
            # One process at a time, if the API runs more than one.
            if central.dialect.name == "postgresql" and source == "app" and not lock.execute(
                    text("SELECT pg_try_advisory_xact_lock(72014010)")).scalar():
                return []
            results = []
            for scope, open_engine in scopes(central):
                if only_due and not _due(central, source, scope):
                    continue
                engine = None
                try:
                    engine = open_engine()
                    result = backup_database(engine, scope, source, full)
                    _record(central, source, scope, True, f"{result['kind']}: {result['rows']} rows")
                except Exception as error:  # the message could contain an address
                    log.error("Backup of %s failed: %s", scope, type(error).__name__)
                    result = {"scope": scope, "error": type(error).__name__}
                    _record(central, source, scope, False, type(error).__name__)
                finally:
                    if engine is not None and engine is not central:
                        engine.dispose()
                results.append(result)
            try:
                if results:
                    prune(source, {scope for scope, _ in scopes(central)})
            except Exception as error:
                log.warning("Could not remove old backups: %s", type(error).__name__)
            return results
    finally:
        _running.release()


def _erase(key: str) -> None:
    """Remove every version. A plain delete on B2 only hides the file."""
    client = _client()
    pages = client.get_paginator("list_object_versions").paginate(Bucket=config.B2_BUCKET, Prefix=key)
    versions = [item["VersionId"] for page in pages
                for item in page.get("Versions", []) + page.get("DeleteMarkers", []) if item["Key"] == key]
    for version in versions:
        client.delete_object(Bucket=config.B2_BUCKET, Key=key, VersionId=version)


def prune(source: str, live: set[str]) -> None:
    """Remove backups older than BACKUP_KEEP_DAYS.

    A database that still exists always keeps its newest chain. A deleted
    school keeps nothing past the limit, including its final copy.
    """
    cutoff = _stamp(datetime.utcnow() - timedelta(days=config.BACKUP_KEEP_DAYS))
    chains: dict[str, dict[str, list[str]]] = {}
    for key in list_keys(f"{source}/"):
        _, scope, chain, _name = key.split("/", 3)
        chains.setdefault(scope, {}).setdefault(chain, []).append(key)
    for scope, by_chain in chains.items():
        names = sorted(by_chain)
        for chain in names[:-1] if scope in live else names:
            if chain < cutoff:
                for key in by_chain[chain]:
                    _erase(key)
    for key in list_keys("deleted/"):
        if key.rsplit("/", 1)[-1].removesuffix(".bin") < cutoff:
            _erase(key)


def start_scheduler(central) -> None:
    def loop():
        time.sleep(90)
        while True:
            try:
                run_all(central, "app", only_due=True)
            except Exception as error:
                log.error("Scheduled backup failed: %s", type(error).__name__)
            time.sleep(300)

    threading.Thread(target=loop, name="backups", daemon=True).start()


# -- The last copy of a school being deleted -------------------------------------

def _rows_of(school_id: int):
    def where(table, query):
        if table.name == "school":
            return query.where(table.c.id == school_id)
        if "school_id" in table.columns:
            return query.where(table.c.school_id == school_id)
        if "scheme_id" in table.columns:
            scheme = SQLModel.metadata.tables["gradingscheme"]
            return query.where(table.c.scheme_id.in_(
                select(scheme.c.id).where(scheme.c.school_id == school_id)))
        return None
    return where


def final_backup(central, school_id: int) -> str:
    now = datetime.utcnow().replace(microsecond=0)
    key = f"deleted/school-{school_id}/{_stamp(now)}.bin"
    value = {"v": 1, "at": now.isoformat(), "central": read_database(central, _rows_of(school_id)), "school": {}}
    with Session(central) as session:
        row = session.exec(select_databases().where(models.SchoolDatabase.school_id == school_id)).first()
    if row:
        engine = school_db._connect(decrypt_secret_bundle(school_id, row.encrypted_url)["url"])
        try:
            value["school"] = read_database(engine)
        finally:
            engine.dispose()
    _put(key, value)
    return key


# -- Restoring --------------------------------------------------------------------

def load_chain(source: str, scope: str, at: datetime | None = None) -> dict:
    """Rebuild {table: {pk: row}} as it was at a moment (the latest by default)."""
    base = f"{source}/{scope}/"
    chains = sorted({key[len(base):].split("/")[0] for key in list_keys(base)})
    if at:
        chains = [chain for chain in chains if chain <= _stamp(at)]
    if not chains:
        raise BackupError("No backup found for that database and time")
    data: dict[str, dict[str, dict]] = {}
    expected = 0
    for key in list_keys(f"{base}{chains[-1]}/"):
        if key.endswith("state.bin"):
            continue
        part = _get(key)
        if at and datetime.fromisoformat(part["at"]) > at:
            break
        if part["seq"] != expected:
            raise BackupError(f"Backup chain is missing file number {expected}")
        expected += 1
        for table, keys in part["deleted"].items():
            for pk in keys:
                data.get(table, {}).pop(pk, None)
        for table, rows in part["rows"].items():
            target = data.setdefault(table, {})
            for row in rows:
                target[_pk(SQLModel.metadata.tables[table], row)] = row
    if not expected:
        raise BackupError("That chain has no full copy")
    return data


def write_database(engine, data: dict, require_empty: bool = True) -> int:
    """Insert rows in one transaction. The tables must already exist."""
    total = 0
    with engine.begin() as connection:
        if require_empty:
            for table in SQLModel.metadata.sorted_tables:
                if table.name not in SKIP_TABLES and connection.execute(select(table).limit(1)).first():
                    raise BackupError(f"The target is not empty ({table.name} has rows)")
        for table in SQLModel.metadata.sorted_tables:
            rows = [{name: _decode(table.columns[name], value)
                     for name, value in row.items() if name in table.columns}
                    for row in data.get(table.name, {}).values()]
            if not rows:
                continue
            connection.execute(table.insert(), rows)
            total += len(rows)
            if engine.dialect.name == "postgresql" and "id" in table.columns and table.c.id.primary_key:
                # New rows must not reuse the ids just inserted.
                connection.execute(text(
                    f"SELECT setval(pg_get_serial_sequence('\"{table.name}\"', 'id'), "
                    f"(SELECT max(id) FROM \"{table.name}\"))"))
    return total


def restore(url: str, data: dict, school: bool, require_empty: bool = True) -> int:
    engine = school_db._connect(school_db.normalize_url(url))
    try:
        if school:
            school_db.prepare_schema(engine)
        else:
            SQLModel.metadata.create_all(engine, checkfirst=True)
        return write_database(engine, data, require_empty)
    finally:
        engine.dispose()
