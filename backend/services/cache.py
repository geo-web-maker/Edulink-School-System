"""Small read cache with two backends: in-process memory or Redis/Key Value.

Rules this module keeps:
* The database stays the source of truth. Any cache failure is a miss.
* Every entry expires.
* A write to a related table invalidates the group (see the session hooks at the
  bottom), so routers do not need to remember to do it.
* Callers must run their permission/ownership checks BEFORE reading the cache.

Invalidation uses random "generation" tokens: a key contains the current token
of its group, so replacing the token makes old entries unreachable. If a token
is evicted a new random one is made, which can only cause a miss.
"""
from __future__ import annotations

import json
import logging
import secrets
import threading
import time
import zlib
from collections import OrderedDict
from typing import Any, Callable

from sqlalchemy import event
from sqlalchemy.orm import Session as OrmSession

from .. import config

log = logging.getLogger("edulink.cache")

# Group -> tables whose writes make that group stale.
GROUP_TABLES: dict[str, set[str]] = {
    "branding": {"school"},
    "features": {"school", "schoolfeature"},
    "results": {"resultsrelease", "student", "studentmark", "subjectsubmission", "gradeband", "gradingscheme"},
    "timetable": {"timetableslot", "period", "coverrequest"},
    "analytics": {"student", "studentmark", "subjectsubmission", "resultsrelease", "gradingprofile",
                  "gradingscheme", "gradeband"},
    "messages": {"notice", "noticedelivery"},
    "classes": {"student"},
    "dashboard": {"student", "teacher"},
}

MEMORY_LIMIT = 2000
COMPRESS_OVER = 1024
GENERATION_TTL = 7 * 24 * 3600


class MemoryBackend:
    name = "memory"

    def __init__(self, limit: int = MEMORY_LIMIT):
        self.limit = limit
        self.data: OrderedDict[str, tuple[float, bytes]] = OrderedDict()
        self.lock = threading.Lock()

    def get(self, key: str) -> bytes | None:
        with self.lock:
            item = self.data.get(key)
            if not item:
                return None
            if item[0] < time.monotonic():
                self.data.pop(key, None)
                return None
            self.data.move_to_end(key)
            return item[1]

    def set(self, key: str, value: bytes, ttl: int, only_new: bool = False) -> None:
        with self.lock:
            current = self.data.get(key)
            if only_new and current and current[0] >= time.monotonic():
                return
            self.data[key] = (time.monotonic() + ttl, value)
            self.data.move_to_end(key)
            while len(self.data) > self.limit:
                self.data.popitem(last=False)

    def flush(self) -> None:
        with self.lock:
            self.data.clear()

    def info(self) -> dict[str, Any]:
        return {"entries": len(self.data), "limit": self.limit}


class RedisBackend:
    name = "redis"

    def __init__(self, url: str):
        import redis  # imported lazily so the app runs without the package
        self.client = redis.Redis.from_url(url, socket_timeout=0.25, socket_connect_timeout=0.25,
                                           max_connections=20)

    def get(self, key: str) -> bytes | None:
        return self.client.get(key)

    def set(self, key: str, value: bytes, ttl: int, only_new: bool = False) -> None:
        self.client.set(key, value, ex=ttl, nx=only_new)

    def flush(self) -> None:
        self.client.flushdb()

    def info(self) -> dict[str, Any]:
        memory, stats = self.client.info("memory"), self.client.info("stats")
        return {"used_bytes": memory.get("used_memory"), "max_bytes": memory.get("maxmemory"),
                "evicted": stats.get("evicted_keys"), "entries": self.client.dbsize()}


class Cache:
    def __init__(self, backend):
        self.backend = backend
        self.hits = self.misses = self.failures = 0
        self._down_until = 0.0
        # Set when an invalidation could not be delivered: everything cached
        # before then is suspect and must be flushed before it is used again.
        self._needs_flush = False

    @property
    def enabled(self) -> bool:
        return config.CACHE_ENABLED

    def _failed(self, error: Exception) -> None:
        self.failures += 1
        self._down_until = time.monotonic() + 30
        log.warning("Cache unavailable: %s", type(error).__name__)

    def _usable(self) -> bool:
        if not self.enabled or time.monotonic() < self._down_until:
            return False
        if self._needs_flush:
            try:
                self.backend.flush()
                self._needs_flush = False
            except Exception as error:
                self._failed(error)
                return False
        return True

    def _generation(self, group: str, scope: str) -> str:
        key = f"g:{group}:{scope}"
        value = self.backend.get(key)
        if value is None:
            self.backend.set(key, secrets.token_hex(4).encode(), GENERATION_TTL, only_new=True)
            value = self.backend.get(key) or secrets.token_hex(4).encode()
        return value.decode()

    def fetch(self, group: str, school_id: int | None, key: str, ttl: int, load: Callable[[], Any]) -> Any:
        """Return the cached JSON value, or load it and store it. None is not cached."""
        scope = "*" if school_id is None else str(school_id)
        full_key = None
        if self._usable():
            try:
                # Tokens are read before loading, so a write that lands during
                # the load leaves this entry under an already-dead key.
                tokens = self._generation(group, "*")
                if scope != "*":
                    tokens += "." + self._generation(group, scope)
                full_key = f"c:{group}:{scope}:{tokens}:{key}"
                raw = self.backend.get(full_key)
                if raw is not None:
                    self.hits += 1
                    body = zlib.decompress(raw[1:]) if raw[:1] == b"z" else raw[1:]
                    return json.loads(body)
            except Exception as error:
                self._failed(error)
                full_key = None
        value = load()
        self.misses += 1
        if full_key is not None and value is not None:
            try:
                body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
                packed = b"z" + zlib.compress(body) if len(body) > COMPRESS_OVER else b"r" + body
                if self.backend.name == "memory":
                    ttl = min(ttl, 60) if group == "features" else ttl
                self.backend.set(full_key, packed, ttl)
            except Exception as error:
                self._failed(error)
        return value

    def invalidate(self, group: str, school_id: int | None = None) -> None:
        if not self.enabled:
            return
        key = f"g:{group}:{'*' if school_id is None else school_id}"
        try:
            self.backend.set(key, secrets.token_hex(4).encode(), GENERATION_TTL)
        except Exception as error:
            self._needs_flush = True
            self._failed(error)

    def clear(self) -> None:
        self.hits = self.misses = self.failures = 0
        self._down_until = 0.0
        self._needs_flush = False
        try:
            self.backend.flush()
        except Exception as error:
            self._failed(error)

    def status(self) -> dict[str, Any]:
        total = self.hits + self.misses
        result: dict[str, Any] = {"backend": self.backend.name, "enabled": self.enabled, "hits": self.hits,
                                  "misses": self.misses, "failures": self.failures,
                                  "hit_rate": round(100 * self.hits / total, 1) if total else None}
        try:
            result.update(self.backend.info())
            result["ok"] = True
        except Exception:
            result["ok"] = False
        return result


def _build() -> Cache:
    if config.REDIS_URL:
        try:
            return Cache(RedisBackend(config.REDIS_URL))
        except Exception as error:
            log.warning("REDIS_URL set but Redis could not be set up: %s", type(error).__name__)
    return Cache(MemoryBackend())


cache = _build()


# -- Automatic invalidation --------------------------------------------------

def _mark(session, table: str, school_id: int | None) -> None:
    for group, tables in GROUP_TABLES.items():
        if table in tables:
            # Branding is also looked up by slug, so it is always cleared whole.
            scope = None if group == "branding" else school_id
            session.info.setdefault("cache_stale", set()).add((group, scope))


@event.listens_for(OrmSession, "after_flush")
def _collect(session, _context):
    for obj in [*session.new, *session.dirty, *session.deleted]:
        table = getattr(obj, "__tablename__", None)
        if not table:
            continue
        school_id = obj.__dict__.get("id") if table == "school" else obj.__dict__.get("school_id")
        _mark(session, table, school_id)


@event.listens_for(OrmSession, "do_orm_execute")
def _collect_bulk(state):
    if state.is_insert or state.is_update or state.is_delete:
        table = getattr(getattr(state.statement, "table", None), "name", None)
        if table:
            _mark(state.session, table, None)


@event.listens_for(OrmSession, "after_commit")
def _apply(session):
    for group, scope in session.info.pop("cache_stale", set()):
        cache.invalidate(group, scope)


@event.listens_for(OrmSession, "after_rollback")
def _discard(session):
    session.info.pop("cache_stale", None)
