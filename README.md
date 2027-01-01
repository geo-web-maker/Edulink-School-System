# EduLink

EduLink is a school-management system for parents, teachers, school
administrators and a platform superadmin. The repository now contains a
FastAPI/SQLModel backend, four independently served React/Vite PWAs, and shared
workspace packages. Phase 1 source work has been implemented, but its build,
API and browser gates remain **pending owner verification**; this is not a
release approval.

## Repository layout

```text
backend/                   FastAPI API, SQLModel models, services, migrations and tests
apps/
  parent/                  Parent PWA (port 5173)
  teacher/                 Teacher PWA (port 5174)
  admin/                   School administrator PWA (port 5175)
  superadmin/              Platform superadmin PWA (port 5176)
packages/
  api-client/              API client and role-specific token storage
  auth/                    Parent, staff and superadmin auth providers
  config/                  Shared app config and Vite/PWA factory
  sync/                    IndexedDB-backed offline sync state and status UI
  ui/                      Shared themes, accessible colours, shells and login UI
tests/e2e/                 Playwright login/theme smoke coverage
.github/workflows/ci.yml  Backend and four-app CI workflow
frontend/                  Legacy single-app source retained for comparison/history
```

Each app has its own Vite entry point and imports only its own role's route
modules. They share UI, auth, API and sync packages, but have independent
local-storage keys and independent build outputs. The old `frontend/` tree is
kept as a legacy reference; it is not the new four-app development entry point.

## Local development

### 1. Install backend dependencies

Run from this repository root:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt -r backend/requirements-dev.txt
cp backend/.env.example backend/.env
```

Set a private `SECRET_KEY`, a local `DATABASE_URL`, and
`ALLOWED_ORIGINS` to include the app origins you use. Development defaults
allow the four local Vite ports (5173–5176). Start the API:

```bash
set -a
. backend/.env
set +a
uvicorn backend.main:app --reload --port 8000
```

In `ENVIRONMENT=development`, SQLite tables are created automatically and
`POST /api/dev/seed` is available for demo data. Production startup does not
call `create_all`; Alembic owns schema changes. The development SMS sender
prints OTPs to the backend log when EgoSMS credentials are not configured.

### 2. Install workspace dependencies

From the repository root:

```bash
npm install
```

The source bundle does not include a generated `package-lock.json`: lockfile
generation was blocked in this execution environment by unavailable npm
registry/cache access. Direct top-level package versions are pinned in the
workspace manifests, but transitive versions are not locked. When registry
access is available, run `npm install` and commit the generated lockfile before
production use. The marks/UNEB workbook preview uses the pinned SheetJS 0.20.3
CDN tarball declared in the root workspace manifest.

### 3. Configure and run the role apps

Copy the relevant environment templates to `.env` and set the API URL. For
parent, teacher and admin, also set the school's pre-login branding slug. The
superadmin template includes the admin-app destination used by the
cross-origin handoff:

```bash
cp apps/parent/.env.example apps/parent/.env
cp apps/teacher/.env.example apps/teacher/.env
cp apps/admin/.env.example apps/admin/.env
cp apps/superadmin/.env.example apps/superadmin/.env
```

Run any app independently from the repository root:

```bash
npm run dev --workspace=@edulink/parent
npm run dev --workspace=@edulink/teacher
npm run dev --workspace=@edulink/admin
npm run dev --workspace=@edulink/superadmin
```

The apps bind to ports 5173, 5174, 5175 and 5176 respectively. In deployment,
`VITE_ADMIN_APP_URL` must resolve to the deployed admin app root origin.
Host each app on its own origin/root; path-based hosting on one shared origin
needs additional Vite base, router basename and PWA scope configuration that
is not included yet. API CORS must allow all four app origins. Each app
registers its own PWA
manifest and service-worker scope. Authenticated API responses are not placed
in a generic service-worker cache; offline IndexedDB databases are scoped by
app role, school and signed-in account. Queued writes stay with the account
that created them and resume when that same account signs back in.

## Authentication and role separation

- Parents use phone number and SMS one-time code.
- Teachers and administrators use separate app login endpoints and receive
  separate JWT audiences (`teacher` or `admin`).
- A staff identity may have both `can_teach` and `is_admin` enabled; this does
  not merge its sessions. Each API checks both the token role/audience and
  the current permission flag on the account.
- Superadmin has its own `superadmin` audience and account guard.
- The prior shared teacher login routes remain as a one-release compatibility
  alias. For a dual-role account that old endpoint chooses the teacher flow;
  new clients must use the role-specific endpoints.
- Superadmin "view as school admin" uses a random, 2-minute, one-use code.
  The database stores only its SHA-256 digest; the code is passed in a URL
  fragment and removed from browser history before the admin app exchanges it
  for its own audience-scoped session. The admin JWT is never written into
  the superadmin app's storage.
- Pending two-factor tokens and first-login password-change tokens are
  restricted to their corresponding role and flow.

The staff-role migration copies existing `teacher.role` values into the new
`can_teach` and `is_admin` flags. Its downgrade cannot exactly reconstruct
which dual-role permissions an account had; review the downgrade note before
using it on a database with dual-role accounts.

## Theme, accessibility and navigation

All four app login shells expose system/light/dark theme selection. A signed-in
user's preference is stored separately per role and account. The shared theme
palette calculates readable foreground colours against configured brand
colours. PDF output uses a fixed light surface and selects a contrasting brand
text colour. On small screens, app shells use safe-area-aware bottom tabs; the
admin shell puts excess destinations in a More sheet. Bottom navigation is
hidden on desktop. Shared CSS sets touch targets and form-control sizes for
mobile use.

## Quality gates and tests

```bash
# Shared UI unit checks (runs with Node only)
npm run test:ui

# App code lint and builds (requires npm dependencies)
npm run lint:apps
npm run build

# Browser login/theme checks (requires npm dependencies and Playwright Chromium)
npx playwright install chromium
npm run test:e2e

# Backend checks (requires Python dependencies)
ruff check backend
python -m pytest -q backend/tests
```

The Playwright suite exercises all four login screens in light and dark mode
at desktop and mobile viewport sizes, and saves screenshots under
`test-results/`. It is a smoke gate, not a substitute for manually reviewing
every screen at both themes and viewport sizes. The GitHub Actions workflow
runs backend Ruff/pytest (including script tests), frontend lint/unit/build,
shared UI tests, native-delivery source tests, and those browser tests.

## Background workers and school calendar

Set `EDULINK_TIMEZONE` to an IANA timezone when deploying outside the default
`Africa/Kampala`. School-facing date-only operations (attendance, due dates,
subscription expiry reminders and dashboards) use this configured zone;
audit/event timestamps remain UTC.

Run the communications worker every minute so scheduled in-app/SMS notices
are delivered and stale claims can be recovered:

```bash
python -m backend.workers.communications_worker
```

Run the subscription expiry reminder worker daily (for example, 08:00 local
time). It sends 14-day and 3-day warnings to the active school owner and
records every attempt idempotently. Each warning has a catch-up window in case
a scheduled run was missed; failed attempts are retried on later daily runs,
and the more urgent 3-day reminder takes priority. The worker never reports
SMS as delivered when the configured EgoSMS provider does not confirm it.

```bash
python -m backend.workers.subscription_notices_worker
```

Example cron schedule (set the host's timezone as shown):

```cron
CRON_TZ=Africa/Kampala
* * * * * cd /srv/edulink && set -a && . /etc/edulink/edulink.env && set +a && .venv/bin/python -m backend.workers.communications_worker
0 8 * * * cd /srv/edulink && set -a && . /etc/edulink/edulink.env && set +a && .venv/bin/python -m backend.workers.subscription_notices_worker
*/5 * * * * cd /srv/edulink && set -a && . /etc/edulink/edulink.env && set +a && .venv/bin/python -m backend.workers.monitor_worker
```

Keep `/etc/edulink/edulink.env` outside the repository with mode `0600`; it
must define the same production `ENVIRONMENT`, `SECRET_KEY`, `DATABASE_URL`
and EgoSMS credentials used by the API. Do not rely on the API process's
environment being inherited by cron. Use a real process supervisor/cron
configuration in production; starting a worker manually once does not create
a recurring schedule.

## Database setup

Use migrations before a production API deployment:

```bash
ENVIRONMENT=production SECRET_KEY=replace-with-a-random-secret \
  DATABASE_URL=sqlite:////tmp/edulink.db \
  python -m alembic -c backend/alembic.ini upgrade head
```

Current revisions are `0001_initial_schema`, `0002_staff_role_flags`,
`0003_impersonation_grants`, `0004_phase2_delivery`,
`0005_deferred_modules`, `0006_completion_integrity`, and
`0007_subscription_expiry_notices`. Run migration checks against a fresh
disposable SQLite database and the target Postgres service before release. CLI
migration execution and Postgres behavior have not been verified in this
sandbox.

## Remaining modules and release status

The previously deferred school modules have now been brought into the source
workspace in the order defined by `../09_MASTER_RUNBOOK.md`: M15 grading
profiles and selective mirroring; M12 staff access and audit; M01–M05 marks,
settings, students, teachers and UNEB readiness; M08 fees; M06–M07 timetable
and attendance; M09–M10 discipline and communications; M11 analytics/reports;
and M13–M14 subscription, dashboard and parent-history gaps. The role apps
expose the corresponding workspaces. See `COMPLETION_REPORT.md` for the
implementation inventory and `OWNER_VERIFY_FINAL.md` for acceptance tests.

Important source-level limits are intentionally retained:

- **UNEB export is not enabled.** The owner must provide the official current
  UNEB workbook; header recognition and editable mapping are not a substitute
  for a validated template.
- **Push notifications are off.** In-app messages and SMS queueing are
  implemented; push is not shown as delivered until FCM credentials and a real
  device/provider integration are configured.
- **Real SMS depends on EgoSMS credentials and credit.** Failed sends remain
  retryable; the app does not fake a successful delivery.
- **Parent Capacitor is the only native shell enabled.** Teacher, Admin and
  Superadmin have separate PWAs and can receive web bundles, but their native
  shells remain gated until Parent APK/device acceptance and teacher offline
  acceptance are completed.
- **Initial brand artwork is now generated.** All four PWAs include 192px/512px
  PNG icons, scalable SVG marks and iOS touch icons. Parent Android has 1024px
  icon and 2732px splash source assets for Capacitor generation. Owner brand
  approval is still required before public release.
- Production Postgres migration execution, private storage, PDF rendering,
  actual SMS, domain/TLS, signed APK generation, OTA rollback and physical
  device behavior require owner infrastructure/credentials and are not marked
  passed here.

Phase 0, Phase 1, Phase 2 and module release gates remain **pending owner
verification**. Source checks passing is not a production release approval.

## Monitoring and caching

Deploy order:

1. `pip install -r backend/requirements.txt` (adds `redis`).
2. Nothing to run by hand: the API applies pending migrations when it starts (Postgres only, not in
   development). If a migration fails, startup stops and the log says why. Set `AUTO_MIGRATE=false`
   to turn this off and run `python -m alembic -c backend/alembic.ini upgrade head` yourself.
3. Deploy the API, then the superadmin and teacher apps.
4. On Render, create a Key Value store in the API's region, set `maxmemory-policy` to `allkeys-lru`,
   and put its internal URL in `REDIS_URL`. Without it the API keeps a small cache in its own memory.
5. Run `python -m backend.workers.monitor_worker` every five minutes. It texts superadmin phones when a
   check is down and prunes error records after 60 days and request totals after 90.
6. Point an outside uptime checker at `/api/health/deep`. The server cannot report that it is down itself.

The workers must run for their health rows to be green.

Settings: `REDIS_URL` (optional), `CACHE_ENABLED` (default true), `SMS_CREDIT_LOW` (default 50).

What is cached: school branding, feature switches, published results, parent messages, the teacher
timetable, teacher class lists, admin dashboard totals, and the analytics summary and term trend. Fee balances, payments and subscription status are
always read from the database. Writes through the app clear the affected entries. If you edit the
database by hand, flush the cache afterwards.

Limits:
- Unsynced writes are what each teacher's device last managed to report. A device that stays offline
  cannot report.
- The database list is a record. The API still uses the one database in `DATABASE_URL`.
- Response times are kept as averages and slowest values, not percentiles.
- With more than one API process and no `REDIS_URL`, a change can take until expiry to show on the others.
