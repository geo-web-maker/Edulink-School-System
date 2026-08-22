# EduLink — Overhaul

Rebuild of the three separate EduLink frontends (Django parent portal,
React teacher_portal, Reflex superadmin) plus the old monolithic
`backend/main.py` into one modular backend and one unified React PWA,
following `EduLink_Overhaul_Guide.md`.

## Layout

```
backend/
  main.py              # wires routers together — no route logic here
  config.py             # every env var, read once
  database.py            # engine/session — swap SQLite→Postgres via DATABASE_URL only
  auth.py                # JWT issue/verify + role & school-scope guards
  models/                 # one file per concern: school, people, grading,
                           # submissions, notes, uneb, auth, results
  routers/                 # one file per resource: parent(_auth), teacher(_auth),
                             # admin, superadmin, grading, uneb, dev(seed)
  services/                 # sms.py, grading_engine.py, template_mapping.py
  alembic/                  # migration scaffold, points at backend/config.py's DATABASE_URL

frontend/
  src/lib/                # api.js, auth.jsx, db.js (Dexie), sync.js (offline write queue)
  src/components/         # SyncStatus, Skeleton, ProtectedRoute, shell/
  src/routes/              # LoginPage, SuperadminLoginPage, parent/, teacher/, admin/
```

## Running it

**Backend**
```
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # fill in SECRET_KEY at minimum
uvicorn main:app --reload --app-dir .
```
First run auto-creates SQLite tables. Hit `POST /api/dev/seed` once to
get a demo school, students, teacher/admin logins, and a grading
scheme to log in and click around with. For Postgres/Neon, set
`DATABASE_URL` in `.env` and run `alembic upgrade head` instead of
relying on the dev auto-create.

**Frontend**
```
cd frontend
npm install
npm run build      # verified clean — see below
npm run dev         # or run the dev server directly
```

## Auth model

- **Parent**: phone → SMS OTP → token. One factor, as it was before.
- **Teacher/admin**: phone + password → SMS OTP → token. Two real
  factors — the earlier version of this build checked neither; that's
  fixed now (`services/passwords.py`, bcrypt via passlib).
- **Superadmin**: username + password → SMS OTP → token. Same two-step
  shape as staff, own account table (`SuperadminAccount`) since
  superadmin isn't school-scoped. First account is created via a
  gated `POST /api/superadmin/bootstrap` (needs `SUPERADMIN_BOOTSTRAP_KEY`
  set in the environment) — remove that env var after using it once.

The two-step logins share one mechanism: step 1 returns a short-lived
(5 min) `pending_token` that step 2 must present along with the OTP.
`auth.py`'s `make_token` now rejects any `extra` claim that collides
with a reserved field (`sub`/`role`/`school_id`/`exp`) — this caught a
real bug during testing where an `extra` dict's `"role"` key silently
overwrote the intended `"pending_2fa:..."` role and would have let
step 2 succeed without a password check ever happening.

## What's real vs stubbed

Built and working end-to-end (tested: seed → login → submit marks →
grading engine → admin approve → results release → parent OTP → UNEB
template fingerprinting):

- Modular backend, Postgres-ready, Alembic scaffolded
- Data-driven grading engine (§5) — schemes/components/bands are rows,
  not `if` branches; verified computing a real O-level grade
- Admin router (§9) — this **did not exist** in the original backend;
  dashboard, student/teacher CRUD, submission review/approve/query,
  results release
- Superadmin router — TOTP-hardened login, school enrollment that
  auto-seeds the right grading scheme(s) for the level/cycles picked
- UNEB completeness dashboard + template fingerprinting/fuzzy-mapping
  engine (§7) — tested against sample headers
- Offline-support columns (`version`, `updated_at`) + 409 conflict
  responses on marks submission
- Unified PWA frontend — one login, one design system, both shell
  variants (sidebar for admin/teacher, top-nav for parent), skeleton
  loaders, sync-status indicator, offline write queue (Dexie), marks
  grid with paste + direct-typing input paths
- `npm run build` verified clean, including the PWA service worker

Deliberately **not** built — flagged in code comments rather than
faked:

- **UNEB template export** (filling a real `.xlsx` via openpyxl) — the
  guide itself calls this an open item blocked on obtaining an actual
  UNEB template; building against a guessed layout risks something
  that looks right and gets rejected by UNEB's validator, worse than
  not having it yet. Everything upstream of it (completeness tracking,
  fingerprinting, mapping confirm/flag/carry-forward) is real.
- **File-upload marks import** (SheetJS + roster-matching preview) —
  paste and direct typing (the higher-value, lower-risk path per the
  guide) are wired into the one shared grid; upload is a documented
  TODO in `TeacherMarks.jsx`.
- **Password reset / forgot-password flow** — admins set a teacher's
  initial password on creation; there's no self-serve reset yet.
- **Fees data** — still hardcoded per student; the guide doesn't
  specify a fee data model, so this wasn't invented.
- App icons — `frontend/public/icons/README.md` notes real PNGs are
  needed before shipping; no placeholder stub was generated in their place.

## Grading scheme note

`backend/models/grading.py`'s default O-level/A-level bands are a
starting point from the guide's own table, not verified against
current UNEB documentation — same caveat the guide itself raises.
Same for `services/template_mapping.py`'s alias dictionary: cold-start
guesses, meant to be extended as real templates get confirmed through
the mapping engine.
