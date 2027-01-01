"""Remove a school from the platform."""
from sqlalchemy import delete, inspect, select, text
from sqlmodel import SQLModel

from .. import models
from . import school_db
from .cache import cache
from .signing_keys import decrypt_secret_bundle

# The record of what the operator did stays.
KEEP = {models.ImpersonationAction.__tablename__}


def erase_database(central, school_id: int) -> bool:
    """Drop this app's tables from the school's own database. False if it has none.

    Refuses a database holding any other school. The empty database itself
    stays at the provider.
    """
    saved = SQLModel.metadata.tables["schooldatabase"]
    with central.connect() as connection:
        row = connection.execute(select(saved.c.encrypted_url).where(saved.c.school_id == school_id)).first()
    if not row:
        return False
    engine = school_db._connect(decrypt_secret_bundle(school_id, row[0])["url"])
    try:
        with engine.begin() as connection:
            if inspect(connection).has_table("school"):
                others = connection.execute(text("SELECT id FROM school WHERE id != :id"), {"id": school_id})
                if others.first():
                    raise RuntimeError("The database holds another school")
            SQLModel.metadata.drop_all(connection)
    finally:
        engine.dispose()
    return True


def delete_school(central, school_id: int) -> None:
    """Delete every central row belonging to the school, in one transaction.

    Run erase_database first: this removes the saved connection to it.
    """
    tables = SQLModel.metadata.tables
    scheme = tables["gradingscheme"]
    with central.begin() as connection:
        own_schemes = select(scheme.c.id).where(scheme.c.school_id == school_id)
        for name in ("gradingcomponent", "gradeband"):
            connection.execute(delete(tables[name]).where(tables[name].c.scheme_id.in_(own_schemes)))
        for table in reversed(SQLModel.metadata.sorted_tables):  # children first
            if table.name not in KEEP and "school_id" in table.columns:
                connection.execute(delete(table).where(table.c.school_id == school_id))
        connection.execute(delete(tables["school"]).where(tables["school"].c.id == school_id))
        heartbeat = tables["heartbeat"]
        connection.execute(delete(heartbeat).where(heartbeat.c.name.in_(
            [f"backup:{source}:school-{school_id}" for source in ("app", "github")])))
    cached = school_db._engines.pop(school_id, None)
    if cached:
        cached[1].dispose()
    cache.clear()
