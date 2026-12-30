from typing import Optional

from sqlmodel import Field, SQLModel


class ResultsRelease(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    class_name: str
    term: str
    year: int
    published: bool = False
    published_at: Optional[str] = None
    grading_version: int = 0
    snapshot_json: str = "{}"
