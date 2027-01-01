"""Schema repair at startup, with Alembic's own commands replaced."""
import pytest
from sqlalchemy import inspect, text
from sqlmodel import SQLModel, create_engine

from backend.services import migrate


@pytest.fixture
def engine(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    yield engine
    engine.dispose()


@pytest.fixture
def alembic_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(migrate.command, "upgrade", lambda _c, target: calls.append(("upgrade", target)))
    monkeypatch.setattr(migrate.command, "stamp", lambda _c, target: calls.append(("stamp", target)))
    return calls


def columns(engine, table):
    return {column["name"] for column in inspect(engine).get_columns(table)}


def test_an_unversioned_database_gains_missing_tables_and_columns(engine, alembic_calls):
    SQLModel.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO school (name, location, plan, level, offers_o_level, offers_a_level, created_at, "
            "primary_color, secondary_color, status, grace_days, sms_credit_balance) VALUES "
            "('Old', '', 'free', 'primary', 0, 0, '', '', '', 'active', 7, 0)"))
        connection.execute(text("ALTER TABLE school DROP COLUMN grace_days"))
        connection.execute(text("ALTER TABLE school DROP COLUMN access_end"))
        connection.execute(text("DROP TABLE heartbeat"))
    assert migrate.ensure_schema(engine) == "updated"
    assert {"grace_days", "access_end"} <= columns(engine, "school")
    assert "heartbeat" in inspect(engine).get_table_names()
    with engine.connect() as connection:
        row = connection.execute(text("SELECT plan, grace_days FROM school")).one()
    assert tuple(row) == ("basic_trial", 7)
    assert alembic_calls == [("stamp", "head")]


def test_an_older_versioned_database_is_migrated(engine, alembic_calls):
    SQLModel.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(64) NOT NULL)"))
        connection.execute(text("INSERT INTO alembic_version VALUES ('0007_subscription_expiry_notices')"))
    migrate.ensure_schema(engine)
    assert alembic_calls[0] == ("upgrade", "head")


def test_a_revision_this_code_does_not_have_is_replaced(engine, monkeypatch):
    monkeypatch.setattr("backend.config.DATABASE_URL", str(engine.url))
    SQLModel.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(64) NOT NULL)"))
        connection.execute(text("INSERT INTO alembic_version VALUES ('49d0fd666ecf')"))
    migrate.ensure_schema(engine)
    assert migrate._current(engine) == {"0009_impersonation_audit"}
