"""Startup migration decisions, without running the real migration chain."""
import pytest
from sqlalchemy import inspect, text
from sqlmodel import SQLModel, create_engine

from backend.services import migrate


@pytest.fixture
def engine(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    yield engine
    engine.dispose()


def stamp(engine, revision):
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(64) NOT NULL)"))
        connection.execute(text("INSERT INTO alembic_version VALUES (:r)"), {"r": revision})


@pytest.fixture
def upgrades(monkeypatch):
    calls = []
    monkeypatch.setattr(migrate.command, "upgrade", lambda _config, target: calls.append(target))
    return calls


def test_an_older_database_is_upgraded(engine, upgrades):
    SQLModel.metadata.create_all(engine)
    stamp(engine, "0007_subscription_expiry_notices")
    assert migrate.ensure_schema(engine) == "migrated"
    assert upgrades == ["head"]


def test_a_current_database_is_left_alone_and_missing_tables_restored(engine, upgrades):
    SQLModel.metadata.create_all(engine)
    stamp(engine, "0008_platform_monitoring")
    assert migrate.ensure_schema(engine) == "up to date"
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE heartbeat"))
    assert migrate.ensure_schema(engine) == "repaired"
    assert "heartbeat" in inspect(engine).get_table_names()
    assert upgrades == []


def test_unversioned_tables_stop_startup(engine, upgrades):
    SQLModel.metadata.create_all(engine)
    with pytest.raises(RuntimeError, match="no Alembic version"):
        migrate.ensure_schema(engine)
    assert upgrades == []
