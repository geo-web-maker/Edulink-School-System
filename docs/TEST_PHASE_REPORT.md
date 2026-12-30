# EduLink verification and repair pass — 21 December 2026

This document records the first pass in which backend dependencies could be
installed and the backend gates actually executed. It supersedes the "BLOCKED /
NOT RUN" status for the items listed under **Covered** below. Everything under
**Not covered** is still open. Nothing is promoted to passed without a log.

Environment: Python 3.12.3, Node 22.24 / npm 10.9.9 (Linux sandbox). Backend
packages installed from `backend/requirements*.txt` (fastapi 0.168.3,
sqlmodel 0.0.51, alembic 1.20.1, weasyprint 70.0, pytest 9.0.2, ruff 0.17.1).

## Covered

| Gate | Result | Notes |
|---|---|---|
| Backend dependency install | PASS | Clean venv, no resolver errors. |
| `python -m compileall -q backend scripts` | PASS | |
| `python -m pytest -q backend/tests scripts/tests` | **PASS — 89/89** | First run: 28 failed / 60 passed. After the repairs below: 89 passed (about 73 s). 87 backend + 2 native-config cases. |
| Alembic `upgrade head` on fresh SQLite | PASS | 0001 through `0007_subscription_expiry_notices`. |
| Alembic `downgrade base` then `upgrade head` | PASS after 2 fixes | Two real migration defects found and fixed (see below). After `downgrade base` only `alembic_version` remains. |
| Model-vs-migration drift check | 3 cosmetic items | No missing tables or columns. See "Remaining drift". |

### Repairs made

**Migration defects (real bugs, fixed in product code)**

1. `0005_deferred_modules.py` downgrade dropped a misspelled table,
   `feeereminderlog`, so every downgrade past 0005 crashed with
   `no such table` and left the database half-downgraded. Corrected to
   `feereminderlog`.
2. `0006_completion_integrity.py` had a no-op downgrade, so rolling back left
   the tables `idempotencyrecord` and `unebcandidatesubject` orphaned. The
   downgrade now drops both (guarded by an existence check).
3. `backend/auth.py`: removed a duplicated `/api/admin/submissions` key in the
   page map (identical value, so no behaviour change).

**Stale test fixtures (product behaviour was correct)**

All 28 initial failures traced to five fixture problems; none to a defect in
the enforcement code. Each fixture was brought in line with the written spec
instead of weakening the rule it exercises:

| Cause | Spec | Fixture fix |
|---|---|---|
| Admin fixtures were not owners, so M12 resolved every page to `off` and returned 403. | M12: non-owner staff default to `off`; the first admin is the owner. | `admin_a`/`admin_b` now `is_staff=True, is_owner=True`. |
| OTP and temporary-password flows returned 502 because the tests run as production with no SMS provider, and the service intentionally refuses to fake delivery. | Never report delivery without a provider-confirmed send. | Autouse `fake_sms_provider` fixture patches `send_sms` in each importing module and records an outbox. Production code is unchanged. |
| Teacher routes returned 403 for class/marks access. | M04: access is scoped by `TeacherSubjectAssignment`. | Added assignment rows for `teacher_a` and `teacher_b`. |
| Parent fee test got 402 before reaching the ownership check. | M13: plan gating returns 402 when the module is off. | The fees test enables `bursar` explicitly. Added `test_parent_fees_blocked_with_402_when_bursar_module_not_on_plan` to pin the plan behaviour. |
| Dual-role staff test user was not an owner. | M12. | Marked `is_staff`/`is_owner`. |

## Not covered (still open)

| Item | Status | Reason / what is needed |
|---|---|---|
| `ruff check backend` | **FAIL — 504 findings** | 438 are E701/E702 (one-line `if x: y` and semicolons), 51 F401 unused imports, 5 F811, 4 E712, 2 E711, 3 F841, 1 F601. Not fixed. Either run `ruff --fix` plus a formatter pass, or relax E701/E702 in `pyproject.toml`; this is a project style decision. Until then the lint gate in CI will fail. |
| `npm install` and every JS gate (`lint:apps`, four Vite builds, `test:ui`, `test:phase2`, Playwright) | **BLOCKED** | `npm install` fails with `ENOTFOUND cdn.sheetjs.com`: the `xlsx` dependency is pinned to a tarball on that host, which this sandbox cannot reach. The JS test results in earlier reports are from the previous session and were **not re-run** here. Needs a network-enabled machine; no `package-lock.json` exists yet. |
| Postgres migration run | NOT RUN | No Postgres service available. SQLite only. |
| `tools/smoke_e2e.py` and live API start | NOT RUN | Not attempted in this pass. Now unblocked on the backend side. |
| `scripts` release gate / worker schedule checks | NOT RUN | |
| Module acceptance groups (M01–M15 in `OWNER_VERIFY_FINAL.md` section 4) | NOT RUN | Still require an owner walk-through. |
| New endpoint-level regression tests | NOT DONE | Only one test was added. The coverage gaps in `COMPLETION_REPORT.md` (fee ledger/receipts, timetable and cover collisions, attendance modes/offline replay, discipline visibility, communications dedup/recovery, analytics snapshots, subscription entitlement, full M12 matrix) remain. |
| SMS, push, PDF/private storage, UNEB official workbook, Android build/sign/OTA | NOT RUN / BLOCKED BY INPUT | Unchanged. Credentials, workbook and devices are required. |

## Findings for follow-up (not fixed)

- **Migration 0006 uses `SQLModel.metadata.create_all()`**. It builds whatever
  the *current* models describe, not the schema as of that revision, so a fresh
  upgrade depends on the model code at the time it runs. Safer to freeze 0006
  to explicit `op.create_table` calls for the tables it introduced.
- **Possibly unused logic**: ruff F841 reports variables assigned but never
  used: `day` in `routers/attendance.py` (lines 70 and 105) and `teacher` in
  `routers/discipline.py` (line 115). These may be harmless leftovers, or a
  date/ownership check that was started and never applied. Review against the
  M07 and M09 specs.
- **Remaining drift (cosmetic)**: `resultsrelease.snapshot_json` is `TEXT` in
  the migration versus SQLModel `AutoString`; `ix_schoolsigningkey_school_id`
  is a plain index in migrations but declared unique in the model. Uniqueness
  is still enforced by the `UNIQUE (school_id)` constraint (verified in the
  created table), so behaviour is correct.

## Next actions, in order

1. On a network-enabled machine: `npm install`, commit `package-lock.json`,
   then run `lint:apps`, `build`, `test:ui`, `test:phase2`, Playwright.
2. Decide the ruff policy and clear the lint gate.
3. Run Alembic on Postgres; run the API and `tools/smoke_e2e.py`.
4. Write the missing endpoint-level tests, then run the module acceptance groups.
5. Provide the UNEB workbook, SMS/FCM/storage credentials and devices for the
   external-integration and Android gates.


---

# Addendum — second pass, 21 December 2026

Environment: same sandbox; Node deps installed with `xlsx` substituted by the
npm-registry build `0.18.5` **for the install only** (`package.json` is
unchanged in the delivered tree, so the pinned 0.20.3 tarball is still what
ships). PostgreSQL 16 installed locally for the migration run. Playwright ran
with the sandbox's preinstalled Chromium 1243 through a temporary config
(`cdn.playwright.dev` is unreachable).

| Gate | Result | Notes |
|---|---|---|
| `npm install` | PASS (with xlsx substitute) | 590 packages. Real install still fails on `cdn.sheetjs.com`. |
| `npm run lint:apps` | **PASS** after 2 fixes | See fixes 4 and 5. |
| `npm run build` (4 role apps) | PASS | parent, teacher, admin, superadmin. |
| `npm run test:ui` | PASS 20/20 | |
| `npm run test:phase2` | PASS 8/8 | |
| Playwright (`login-themes`) | PASS 8/8 | 4 apps x light/dark, desktop + mobile. |
| Live API + `tools/smoke_e2e.py` | **PASS** core 29/29, extra 9/9 | First run was core 14/29; cause fixed in dev seed (fix 3). |
| Alembic on **Postgres 16** | **PASS** after 2 fixes | up, down to base (only `alembic_version` left), up again. Legacy-row data migration verified. |
| Alembic on SQLite | PASS | up/down/up still clean. |
| `pytest backend/tests scripts/tests` | PASS 89/89 | Re-run after all changes. |

## Fixes in this pass

4. **Postgres migration bug (0005 upgrade):** `WHERE is_admin = 1` compared a
   boolean to an integer, which fails on Postgres (SQLite hid it). Now
   `IS TRUE`, and `is_owner` is set through a bound boolean.
   Verified with seeded legacy rows: first admin becomes owner with `edit`
   on all 12 pages, second admin gets `view`, teacher untouched, plan `paid`
   becomes `standard`.
5. **Postgres migration bug (0005 downgrade):** `feereminderlog` (FK to
   `notice`) was dropped after `notice`. Reordered.
6. **Dev seed was stale vs spec (`/api/dev/seed`):** admin was not an owner
   (M12), the teacher had no assignment row (M04), and plan `"paid"` is not a
   plan (defaults to `basic_trial`, bursar off). Seed now matches the spec.
   Product enforcement code unchanged.
7. **Lint config:** removed three `eslint-disable ... react-hooks/exhaustive-deps`
   comments that referenced a plugin that is not configured (rule-not-found
   errors), and ignored `dist/`, `node_modules/` and `test-results/` so lint
   gives the same result before or after a build.

## Still open

| Item | Status | Reason |
|---|---|---|
| `ruff check backend` | FAIL, 503 findings | Unchanged policy decision (E701/E702 style). |
| Smoke check "minimum app version endpoint" | FAIL (informational) | Probes `/api/app/min-version`; the app now exposes `min_native_version_code` via `/api/app-bundles/{app}/latest`. Update the check or add the route. |
| Smoke test against Postgres | NOT RUN | The script reads OTPs through `sqlite3`; SQLite only. |
| Real `npm install` | BLOCKED | `cdn.sheetjs.com` unreachable; no `package-lock.json` at the workspace root yet. |
| Module acceptance M01–M15 | NOT RUN | Needs an owner walk-through. |
| Endpoint-level regression tests (fees, timetable, attendance, discipline, comms, analytics, subscription, M12 matrix) | NOT DONE | Not written. |
| SMS, push, PDF/private storage, UNEB workbook, Android | BLOCKED BY INPUT | Credentials, workbook and devices required. |
| Migration 0006 `create_all()` and F841 unused variables | Unchanged | See findings above. |

## Lint gate cleared (same day)

`ruff check backend` now passes (was 503 findings).

- `pyproject.toml`: `E701` and `E702` added to `ignore`. The one-line style is
  the project convention (438 findings, no behaviour impact).
- 51 unused imports and 5 redefinitions removed with `ruff check --fix`
  (safe fixes only). One removal was wrong and was reverted: in
  `routers/teacher_auth.py`, `legacy_router` is a deliberate re-export used by
  `main.py`; it is now marked as an explicit re-export. All other removed
  names were checked for use by other modules.
- `F841`: in `routers/attendance.py` the unused `day` assignments were dropped
  but the `_parse_date(date)` calls kept, because they validate input (400 on a
  bad date). In `routers/discipline.py` the unused `db.get(Teacher, ...)` was
  removed. It never checked anything; if an active-teacher check was intended
  there, it was never implemented. Worth a deliberate decision against M09.
- `E711`/`E712` in SQLAlchemy queries (`services/notifications.py`,
  `routers/superadmin.py`, `workers/subscription_notices_worker.py`) now use
  `.is_(True)` / `.is_(None)`. Not Python `is`, which would break the query.

Re-verified after the changes: pytest 89/89, API import OK, smoke core 29/29
and extra 9/9, `compileall` OK.


---

# Addendum — third pass, 21 December 2026 (regression tests)

Gate status after this pass: `ruff check backend` passes; `pytest backend/tests scripts/tests`
**144 passed** (was 89). JS, Postgres and smoke gates were not re-run in this pass (no
frontend/migration changes were made).

## New test files (55 tests)

| File | Tests | Covers |
|---|---|---|
| `test_m12_access_matrix.py` | 20 | Generated from the live route table. Every page-mapped admin route refuses `off`; GET allowed and writes refused at `view`; `edit` passes the gate; page access does not cross pages; revoked staff token stops at once; audit log needs the `staff` page; unmapped admin routes must be on a reviewed list (a new unguarded route fails the suite); owner-only routes refuse non-owner staff. |
| `test_regression_fees.py` | 16 | M08: class-rule matching and S1-S3 ranges, optional opt-in, adjustments, brought-forward, balance and overpayment, same `client_id` twice, `client_id` reuse conflict, unique sequential receipt numbers, invalid payments, void rules, defaulter statuses, 24 h reminder throttle, parent ownership across fees/receipt PDF, cross-school isolation, audit entries. |
| `test_regression_timetable_attendance.py` | 19 | M06: teacher double-booking, slot validation, effective-tomorrow, freeze once a register exists, period validation, ETag/304, cover request idempotency and who may respond, admin cover resolve rules, cross-school cover. M07: timetable authority, declared cover is `accepted_unconfirmed`, future/stale/invalid input, offline replay by `client_id`, offline version conflict kept for admin, mid-day absence flag, `first_teacher` lock, `class_teacher` mode, correction rules, chronic-absence threshold. |

## Product defects found by these tests and fixed

1. **Owner-only gap (M12).** `/api/admin/domains*` and `/api/admin/mobile-builds*` were guarded by the admin role only. A non-owner staff member with every page `off` could request domains, run DNS verification and trigger mobile builds. Added `require_owner()` in `auth.py` and applied it to both routers. *This is a behaviour change: confirm owner-only is what you want for these two areas (the spec states owner-only only for subscription, which was already enforced).*
2. **Empty response bodies after commit.** Production sessions expire objects on commit, so `model_dump()` after `db.commit()` returned `{}`. Fixed with `db.refresh()` in: bursar adjustments and void, discipline review, subscription school update / scheduled-payment tick / support reply, timetable cover resolve and respond, student status change. Callers that read these bodies were getting empty objects.
3. **Re-saving school periods always failed.** `PUT /api/admin/periods` queued deletes and inserts in one flush; inserts ran first and hit `uq_period_school_number`. Added a flush between them.

## Still NOT covered

| Item | Status |
|---|---|
| Endpoint regression tests: **discipline visibility, communications dedup/recovery, analytics snapshots, subscription entitlement/expiry/reminder idempotency** | NOT WRITTEN. Discipline was read and designed, not written. |
| Full M12 matrix for teacher and parent role routes (only the admin side is generated) | NOT DONE |
| Re-run of Playwright, JS gates, Postgres migrations and `smoke_e2e.py` after this pass | NOT RE-RUN |
| M01-M15 owner walk-through; walk-through script | NOT DONE (needs owner; script not written) |
| SMS, push, PDF/private storage, UNEB workbook, Android | BLOCKED BY INPUT |
| Real `npm install` (`cdn.sheetjs.com`), `package-lock.json` | BLOCKED, unchanged |

## Notes

- The fee reminder test skips itself if SMS credits are not provisioned; it ran and passed here.
- Several attendance tests skip on Sundays (no timetable day). Today was a Monday.
- Possible gap to review: teacher `POST /api/teacher/cover-requests` does not check that `original_teacher_id` belongs to the same school (admin cover requests do).
