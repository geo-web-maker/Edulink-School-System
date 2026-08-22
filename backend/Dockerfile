FROM python:3.11-slim

# WeasyPrint system deps (guide-driven: Render deploy via Dockerfile,
# so these are just apt-get installed once rather than hoping a
# buildpack happens to include them).
#
# libgdk-pixbuf-2.0-0 (hyphen before "2.0"), not libgdk-pixbuf2.0-0 --
# python:3.11-slim's underlying Debian base moved to trixie (Debian 13),
# which dropped the old transitional package name entirely. The old
# name still works on older Debian bases (bookworm/bullseye), but not
# here -- pin to the current name.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpango-1.0-0 libpangocairo-1.0-0 libcairo2 libgdk-pixbuf-2.0-0 \
    libffi-dev shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Build context is this repo's backend/ folder (Render "root directory"
# set to backend/) -- but the code inside uses relative imports
# (`from .config import ...`, `from ..database import ...`) that only
# work if it's loaded as a package named `backend`. So it's copied into
# a subdirectory of that name inside the image rather than flattened
# into /app directly.
COPY requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY . backend

ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT}"]
