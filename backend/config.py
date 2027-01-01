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
# IANA timezone used for date-only school operations (timestamps remain UTC).
EDULINK_TIMEZONE = os.getenv("EDULINK_TIMEZONE", "Africa/Kampala")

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
        "https://edulink-school-system.vercel.app,http://localhost:5173,http://localhost:5174,http://localhost:5175,http://localhost:5176,http://127.0.0.1:5173,http://127.0.0.1:5174,http://127.0.0.1:5175,http://127.0.0.1:5176",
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


# Phase 2 delivery, domain tenancy and signing-key vault.
DOMAIN_TENANCY_ENFORCED = os.getenv(
    "DOMAIN_TENANCY_ENFORCED", "true" if ENVIRONMENT == "production" else "false"
).strip().lower() in {"1", "true", "yes", "on"}
TRUSTED_PROXY_IPS = {value.strip() for value in os.getenv("TRUSTED_PROXY_IPS", "").split(",") if value.strip()}
OWNER_DOMAIN = os.getenv("OWNER_DOMAIN", "edulink.example")
EDGE_DOMAIN = os.getenv("EDGE_DOMAIN", "edge.edulink.example")
MINIMUM_CLIENT_BUILD = int(os.getenv("MINIMUM_CLIENT_BUILD", "1"))
CLIENT_UPGRADE_URL = os.getenv("CLIENT_UPGRADE_URL", "")

# Private S3-compatible bucket for encrypted school signing keys, APKs and web bundles.
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "")
S3_REGION = os.getenv("S3_REGION", "us-east-1")
S3_BUCKET_PRIVATE = os.getenv("S3_BUCKET_PRIVATE", "")
S3_KEY = os.getenv("S3_KEY", "")
S3_SECRET = os.getenv("S3_SECRET", "")
KEY_ENCRYPTION_MASTER_KEY = os.getenv("KEY_ENCRYPTION_MASTER_KEY", "")

# CI orchestration. The build token can only access build context/completion endpoints.
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "")
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main")
MOBILE_BUILD_TOKEN = os.getenv("MOBILE_BUILD_TOKEN", "")
RELEASE_PUBLISH_KEY = os.getenv("RELEASE_PUBLISH_KEY", "")

# Cache. Empty REDIS_URL keeps a small in-process cache; set it to the Render
# Key Value internal URL to share the cache between processes.
REDIS_URL = os.getenv("REDIS_URL", "")
CACHE_ENABLED = os.getenv("CACHE_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}

# Backups: a private Backblaze B2 bucket, reached through its S3 endpoint.
B2_ENDPOINT = os.getenv("B2_ENDPOINT", "")
B2_REGION = os.getenv("B2_REGION", "us-west-004")
B2_BUCKET = os.getenv("B2_BUCKET", "")
B2_KEY_ID = os.getenv("B2_KEY_ID", "")
B2_APPLICATION_KEY = os.getenv("B2_APPLICATION_KEY", "")
BACKUP_ENABLED = os.getenv("BACKUP_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
BACKUP_INTERVAL_MINUTES = max(15, int(os.getenv("BACKUP_INTERVAL_MINUTES", "60")))
BACKUP_FULL_EVERY_HOURS = max(1, int(os.getenv("BACKUP_FULL_EVERY_HOURS", "24")))
BACKUP_KEEP_DAYS = max(1, int(os.getenv("BACKUP_KEEP_DAYS", "30")))

# Monitoring
SMS_CREDIT_LOW = int(os.getenv("SMS_CREDIT_LOW", "50"))

# Run pending database migrations when the API starts (Postgres only).
AUTO_MIGRATE = os.getenv("AUTO_MIGRATE", "true").strip().lower() in {"1", "true", "yes", "on"}
