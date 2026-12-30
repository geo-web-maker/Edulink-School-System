#!/usr/bin/env bash
# Run the current EduLink workspace gates independently and record failures.
# Run from the EduLink repo root (backend/, apps/, packages/, scripts/).
# Usage: bash ../tools/run_checks.sh
set +e
ROOT="$(pwd)"
REPORT="$ROOT/CHECK_REPORT.md"
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROWS=""
row() { ROWS="${ROWS}| $1 | $2 | $3 |\n"; printf '%s: %s %s\n' "$2" "$1" "$3"; }

[ -d backend ] && [ -f package.json ] || { echo "Run from the EduLink repository root."; exit 2; }

# Node-only source tests remain useful even without npm dependencies.
if npm run test:ui >/tmp/edulink-test-ui.log 2>&1; then
  row PASS "npm run test:ui" "$(grep -E '# (tests|pass|fail) ' /tmp/edulink-test-ui.log | tr '\n' ' ')"
else
  row FAIL "npm run test:ui" "see /tmp/edulink-test-ui.log"
fi
if npm run test:phase2 >/tmp/edulink-test-phase2.log 2>&1; then
  row PASS "npm run test:phase2" "$(grep -E '# (tests|pass|fail) ' /tmp/edulink-test-phase2.log | tr '\n' ' ')"
else
  row FAIL "npm run test:phase2" "see /tmp/edulink-test-phase2.log"
fi

# Install backend dependencies only when a virtualenv is already available or
# can be created. A package-index outage is recorded, not hidden.
if [ -d .venv ]; then
  . .venv/bin/activate
else
  python3 -m venv .venv >/tmp/edulink-venv.log 2>&1
  if [ -d .venv ]; then . .venv/bin/activate; fi
fi
if [ -x .venv/bin/python ]; then
  if .venv/bin/pip install -q -r backend/requirements.txt -r backend/requirements-dev.txt >/tmp/edulink-pip.log 2>&1; then
    row PASS "backend dependencies" "installed in .venv"
  else
    row SKIP "backend dependencies" "could not install; see /tmp/edulink-pip.log"
  fi
else
  row SKIP "backend dependencies" "Python venv unavailable"
fi

if python -m compileall -q backend; then
  row PASS "python -m compileall -q backend" "Python syntax only"
else
  row FAIL "python -m compileall -q backend" "syntax error"
fi
if python -m pytest -q backend/tests scripts/tests >/tmp/edulink-pytest.log 2>&1; then
  row PASS "pytest backend/tests scripts/tests" "$(tail -1 /tmp/edulink-pytest.log)"
else
  if grep -q "No module named 'sqlmodel'" /tmp/edulink-pytest.log; then
    row SKIP "pytest backend/tests scripts/tests" "sqlmodel unavailable; see /tmp/edulink-pytest.log"
  else
    row FAIL "pytest backend/tests scripts/tests" "see /tmp/edulink-pytest.log"
  fi
fi
if command -v ruff >/dev/null 2>&1; then
  if ruff check backend; then row PASS "ruff check backend" ""; else row FAIL "ruff check backend" "lint findings"; fi
else
  row SKIP "ruff check backend" "ruff is not installed"
fi

# Alembic chain is isolated from development create_all and uses disposable DB.
rm -f /tmp/edulink_alembic_check.db
if DATABASE_URL="sqlite:////tmp/edulink_alembic_check.db" ENVIRONMENT=production SECRET_KEY=temporary-check-only python -m alembic -c backend/alembic.ini upgrade head >/tmp/edulink-alembic.log 2>&1; then
  row PASS "alembic upgrade head (fresh SQLite)" ""
else
  if grep -q "No module named 'sqlmodel'" /tmp/edulink-alembic.log; then
    row SKIP "alembic upgrade head (fresh SQLite)" "sqlmodel unavailable; see /tmp/edulink-alembic.log"
  else
    row FAIL "alembic upgrade head (fresh SQLite)" "see /tmp/edulink-alembic.log"
  fi
fi

# Workspace dependencies are installed once at the root, never per-app.
if [ -d node_modules ] && [ -x node_modules/.bin/vite ]; then
  if npm run lint:apps >/tmp/edulink-lint.log 2>&1; then row PASS "npm run lint:apps" ""; else row FAIL "npm run lint:apps" "see /tmp/edulink-lint.log"; fi
  if npm run build >/tmp/edulink-build.log 2>&1; then row PASS "npm run build (four role apps)" ""; else row FAIL "npm run build (four role apps)" "see /tmp/edulink-build.log"; fi
  if [ -x node_modules/.bin/playwright ]; then
    if npm run test:e2e >/tmp/edulink-e2e.log 2>&1; then row PASS "npm run test:e2e" ""; else row FAIL "npm run test:e2e" "see /tmp/edulink-e2e.log"; fi
  else
    row SKIP "npm run test:e2e" "Playwright dependency is absent"
  fi
else
  row SKIP "npm run lint:apps / build / test:e2e" "run npm install at root in a network-enabled environment"
fi

printf "# Check report\n\nRun on %s\n\n| Result | Step | Detail |\n|---|---|---|\n%b" "$(date -u +%Y-%m-%dT%H:%MZ)" "$ROWS" > "$REPORT"
echo "Wrote $REPORT"
