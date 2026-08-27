"""
Central config -- everything env-driven lives here so nothing else
in the backend reads os.environ directly.
"""
import os

# Security-critical fix: this used to default to a hardcoded string
# ("edulink-dev-secret-change-in-production") whenever SECRET_KEY was
# unset, which meant a deploy that forgot to set the real env var would
# sign every JWT (including superadmin tokens) with a secret sitting in
# the source. Now: real key required except in explicit local dev.
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    if ENVIRONMENT == "development":
        SECRET_KEY = "edulink-dev-secret-change-in-production"
    else:
        raise RuntimeError(
            "SECRET_KEY must be set (ENVIRONMENT is not 'development'). "
            "Refusing to start with a guessable JWT signing key."
        )

# CORS: explicit origin list. "*" cannot be combined with
# allow_credentials=True (Starlette drops the ACAO header entirely when
# it is), so the real deployed frontend origin(s) must be named here.
# Comma-separated in the env var, e.g.
# "https://edulink-school-system.vercel.app,http://localhost:5173"
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "ALLOWED_ORIGINS",
        "https://edulink-school-system.vercel.app,http://localhost:5173",
    ).split(",")
    if o.strip()
]

# Neon Postgres in prod, local SQLite for dev with zero setup.
# Guide S2: Postgres via Neon, not Mongo/Supabase -- relational integrity
# for School -> Student -> Submission -> Mark.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./edulink.db")

EGOSMS_USERNAME = os.getenv("EGOSMS_USERNAME", "")
EGOSMS_PASSWORD = os.getenv("EGOSMS_PASSWORD", "")
EGOSMS_SENDER = os.getenv("EGOSMS_SENDER", "EduLink")

JWT_ALGORITHM = "HS256"
JWT_EXPIRY_DAYS = 30

# Superadmin: password + SMS OTP two-factor, same shape as teacher login
# (routers/superadmin.py). This key gates the one-time /bootstrap
# endpoint that creates the first superadmin account -- set it only
# during initial setup, then remove/rotate it. Never sent to the client.
SUPERADMIN_BOOTSTRAP_KEY = os.getenv("SUPERADMIN_BOOTSTRAP_KEY", "")

# School logo storage (services/cloudinary_upload.py). Format:
# cloudinary://<api_key>:<api_secret>@<cloud_name>. Empty in dev -- the
# branding-upload endpoint raises a clear error rather than silently
# writing to local disk (which wouldn't survive a Render redeploy).
CLOUDINARY_URL = os.getenv("CLOUDINARY_URL", "")
