"""Phase 2 tenant domains and mobile/web delivery records."""
from datetime import datetime
from typing import Optional

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class SchoolDomain(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("domain", name="uq_schooldomain_domain"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    domain: str = Field(index=True, max_length=253)
    kind: str = Field(max_length=16)  # api | parent | teacher | admin
    root_domain: str = Field(max_length=253)
    verification_token: str = Field(max_length=128)
    verified_at: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class SchoolSigningKey(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True, unique=True)
    object_key: str = Field(max_length=500)
    key_alias: str = Field(max_length=128)
    encrypted_secrets: str
    certificate_fingerprint: str = Field(max_length=128)
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class MobileBuild(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    app: str = Field(max_length=16)  # parent | teacher | admin | superadmin
    status: str = Field(default="queued", max_length=16)
    version: str = Field(max_length=32)
    version_code: int = Field(default=1)
    workflow_run_id: Optional[str] = None
    workflow_run_url: Optional[str] = None
    apk_object_key: Optional[str] = None
    sha256: Optional[str] = Field(default=None, max_length=64)
    size_bytes: Optional[int] = None
    certificate_fingerprint: Optional[str] = None
    failure_reason: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    finished_at: Optional[str] = None


class WebBundleRelease(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    app: str = Field(index=True, max_length=16)
    version: str = Field(max_length=32)
    min_native_version_code: int = Field(default=1)
    bundle_object_key: str = Field(max_length=500)
    sha256: str = Field(max_length=64)
    size_bytes: int
    active: bool = Field(default=True)
    release_notes: str = Field(default="")
    published_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
