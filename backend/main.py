"""
EduLink API -- unified backend for the parent/teacher/admin/superadmin
PWA. This file only wires routers together; every route lives in
backend/routers/*, every table in backend/models/*, every non-trivial
piece of logic in backend/services/*. See ../README.md for the map.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import ENVIRONMENT
from .database import create_db_and_tables
from .routers import admin, grading, parent, parent_auth, schools_public, superadmin, teacher, teacher_auth, uneb

app = FastAPI(title="EduLink API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten to the deployed frontend origin(s) in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(schools_public.router)
app.include_router(parent_auth.router)
app.include_router(parent.router)
app.include_router(teacher_auth.router)
app.include_router(teacher.router)
app.include_router(admin.router)
app.include_router(superadmin.router)
app.include_router(grading.router)
app.include_router(uneb.router)

# Security-critical fix: this was previously included unconditionally,
# which means POST /api/dev/seed -- an unauthenticated endpoint that
# creates a superadmin account with a hardcoded password -- was live in
# any deploy, including production. Only wire it up in local dev now.
if ENVIRONMENT == "development":
    from .routers import dev
    app.include_router(dev.router)


@app.on_event("startup")
def on_startup():
    # Dev convenience for a fresh SQLite DB. In any environment with
    # DATABASE_URL pointed at Postgres, run `alembic upgrade head`
    # instead and drop this call (see backend/alembic/README or the
    # root README's "Running it" section).
    create_db_and_tables()


@app.get("/api/health")
def health():
    return {"status": "ok"}
