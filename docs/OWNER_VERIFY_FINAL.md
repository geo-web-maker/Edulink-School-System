# EduLink final owner verification checklist

> **Update 2026-12-21 (verification pass).** Backend dependencies were installed and
> the backend gates executed: pytest 89/89 pass, Alembic 0001→0007 upgrade and
> downgrade/upgrade pass on SQLite, two migration bugs fixed. Ruff fails (504
> findings), npm is blocked (`cdn.sheetjs.com` unreachable), and Postgres, smoke,
> browser, Android and module acceptance are still not run. See
> `TEST_PHASE_REPORT.md`. Where older text below says pytest or Alembic is
> blocked or not run, this note supersedes it; older P0 "PARTIAL" cards keep
> their status until the remaining gates pass.


**Status:** source implementation delivered; release verification pending.
The owner previously authorized progression while they run the tests. This
checklist is the acceptance record to complete before production use.

## 1. Clean setup and reproducible dependencies

From the `edulink/` repository root:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt -r backend/requirements-dev.txt
cp backend/.env.example backend/.env
# Fill a real random SECRET_KEY, DATABASE_URL, ALLOWED_ORIGINS and provider settings.

npm install
# Commit the generated package-lock.json after reviewing it.
```

The build in this chat environment could not install packages because the
package index/cache was unavailable. The tested commands and results are
recorded in `COMPLETION_REPORT.md`.

## 2. Run source and backend gates

```bash
npm run test:ui             # 20/20 passed in the source-only run
npm run test:phase2         # 8/8 passed in the source-only run
python -m compileall -q backend
ruff check backend
python -m pytest -q backend/tests scripts/tests
```

Then run the complete migration chain through `0007_subscription_expiry_notices`
on a fresh disposable SQLite database and the target Postgres version:

```bash
rm -f /tmp/edulink-final.db
ENVIRONMENT=production SECRET_KEY=replace-with-a-random-secret \
DATABASE_URL=sqlite:////tmp/edulink-final.db \
python -m alembic -c backend/alembic.ini upgrade head
```

Also run downgrade/upgrade on a disposable database, then start the API and
run `python tools/smoke_e2e.py`. Never use a production database for migration
downgrade tests.

## 3. Run app builds and browser tests

```bash
npm run lint:apps
npm run build
npm run build:parent
npm run build:teacher
npm run build:admin
npm run build:superadmin
npx playwright install --with-deps chromium
npm run test:e2e
```

Inspect all role-app pages manually in light and dark themes at desktop and
mobile widths. Check mobile safe areas, bottom tabs/More sheet, 44px touch
targets, empty/loading/error/offline states, permission-hidden navigation,
read-only page behavior, and parent/teacher workflows. The existing automated
browser suite is login/theme smoke coverage, not a full manual visual review.

## 4. Module acceptance groups

**Automated-test coverage warning:** the current backend suite has 68 pytest
test functions, but does not yet encode every endpoint/rule in all M01–M15
specifications. Treat the rows below as owner acceptance criteria, not as an
assertion that each item has an existing passing automated test. As the
backend dependencies are restored, add focused endpoint/regression tests for
any row without coverage before closing that module's gate.

Use each exact `specs/M*.md` file as the detailed behavior contract. Run the
backend endpoint tests and `tools/smoke_e2e.py` for every applicable group.

| Modules | Required owner test |
|---|---|
| M15 grading profiles | Profile resolution specificity, preset apply/dry-run, mirror hidden/view/edit, admin cannot see hidden keys, stale version 409, profile change does not alter frozen released reports, preview and history/revert. |
| M01 marks/import | Teacher assignment boundary, component max/range/rounding, zero vs blank, draft vs submit, missing-component guard, approved lock, client idempotency, conflict resolution, spreadsheet preview matched by name/index. |
| M02 settings | Mirrored keys only, view-only cannot save, audit records, subjects/attendance-mode settings and next-day effect. |
| M03 students | Search, parent-phone masking, edit, duplicate guard, status change warning/confirm, promotion preview/commit, optional subjects and import validation. |
| M04 teachers | Teacher creation/edit, class-teacher/subject assignment, removal, audit, owner protections and active assignment permissions. |
| M05 UNEB | S3/S4/S6 candidate setup, missing index blockers, assigned teacher component score, cross-school/assignment rejection, known/unknown template mapping. Do not enable export before the official workbook is installed and checked against sample output. |
| M12 staff access | Every page `off`/`view`/`edit`, route/API authorization for reads and writes, UI link hiding, owner cannot be removed/reduced, append-only audit log. |
| M08 fees | Charge totals, optional fee opt-in, adjustment/brought-forward math, same payment client ID twice, receipt number uniqueness, parent ownership across all routes and PDF, defaulter report. |
| M06 timetable | Period/slot collision, cover request/approval, effective-from-next-day behavior, no timetable rewrite after attendance locks the current day. |
| M07 attendance | All attendance modes, correct teacher per period/class teacher, cover check, lock, correction request/approval, stale version 409, offline queue/conflict/replay, future/old date constraints. |
| M09 discipline | Teacher assigned-class restriction, administrator review, parent cannot see unreviewed entry, role-specific history and notification. |
| M10 communications | Audience resolution, same-parent multi-child deduplication, preferences, in-app inbox, SMS dispatch status, worker crash/stale-claim retry. Push must remain OFF. |
| M11 analytics/reports | Only released/approved marks included, active profile pass-mark, ranking/grade distribution/trend, job polling, large-class performance, PDF data and release-snapshot integrity. |
| M13 subscription | Superadmin plans/features/invoices/payments/schedules, owner-only school view/support, plan feature disables API and UI, expiry state, 14-/3-day reminder idempotency and retry. |
| M14 gaps | Parent only sees own children, module chips hidden when disabled, past released results remain after class changes, dashboard counters respect staff access and feature entitlements. |

## 5. Worker schedules and timezone

Set `EDULINK_TIMEZONE` to the school's IANA timezone; default is
`Africa/Kampala`. Run the communications worker every minute and the
subscription reminder worker daily (08:00 local time is the documented
example). Use the cron commands in `README.md` and a production supervisor.

Verify that:
- SMS is counted as delivered only after EgoSMS confirms it.
- Failed notice claims can be recovered without duplicate sends after a
  worker crash.
- The 3-day expiry warning is prioritized when the earlier 14-day notice
  remains failed.
- Expiry dates and attendance/due-date operations use the expected local day.

## 6. External integrations and production hardening

- Configure and test EgoSMS sender credentials, sender ID, balance/credit and
  real delivery to an owner/parent/staff test device.
- Keep push disabled until FCM credentials exist for each native Android
  package and real notification acceptance has passed.
- Verify PDF libraries and receipt/report rendering, private object storage,
  object expiry/signing, backup restore and access-control policies.
- Configure verified domains, DNS TXT/CNAME proofs, TLS, trusted proxy IPs,
  CORS and the domain-tenant resolution tests.
- Verify invoice/payment reconciliation against the actual approved payment
  methods; no live mobile-money provider is implied by the ledger UI.
- Supply and validate the real current UNEB workbook and exact mapping/export
  layout before enabling a download button or claiming a UNEB file was made.
- Review and approve the generated EduLink PWA/Android icon artwork before public release. All four apps now ship 192px/512px PNG, SVG and Apple touch icons; Parent Android source icon/splash assets are in `apps/parent/resources/`. After `npm install` and Android platform generation, run `npm run assets:parent:android` from the repository root, then inspect the generated mipmaps/splash on a physical device.

## 7. Android and live update acceptance

Only the **Parent Capacitor shell** is enabled in the source delivery at this
point. Follow `docs/ANDROID_RELEASE.md` and the Android checklist in
`OWNER_VERIFY.md`:

- Build the Parent APK on the configured GitHub runner and validate signature,
  package id, checksum, school identity, private artifact URL and version.
- Back up and restore the per-school key; verify the restored certificate
  fingerprint before using it to sign an update.
- Install on a physical device, validate native secure token storage/logout,
  school identity immutability, update success, broken-bundle rollback and
  426 forced-upgrade behavior.
- Test with at least two schools and prove tenant/build/key isolation.
- Complete Teacher web-app offline marks and queue acceptance before enabling
  a Teacher Capacitor shell. Admin and Superadmin native shells follow after
  separate product/role acceptance; do not imply they already exist.

## 8. Exact sandbox verification record

The source-only checks already performed in this handoff are:

- `npm run test:ui`: **20/20 passed**, including PWA and Parent Android artwork/generator assets.
- `npm run test:phase2`: **8/8 passed**.
- `python -m pytest -q scripts/tests`: **2/2 passed** (native configuration tests only).
- `python -m compileall -q backend`: passed.
- JSX/TSX syntax transpilation: **68 files passed**.
- `node --check` JavaScript scan: **37 files passed** in the latest scoped re-run.
- Workspace package JSON and all three GitHub workflow YAML files parsed.

These checks did **not** run backend pytest because `sqlmodel` is missing,
and did **not** run Vite/lint/browser builds because workspace dependencies
are absent (`vite` / `eslint` not found). Alembic CLI, Postgres, SMS, PDF
storage, APK signing, OTA and device tests remain NOT RUN. Re-run and update
this checklist with actual logs before closing the release gate.


### 8a. Verification pass of 2026-12-21 (backend)

- `python -m compileall -q backend scripts`: passed.
- `python -m pytest -q backend/tests scripts/tests`: **89 passed** (after fixture repairs; first run 28 failed).
- Alembic on fresh SQLite: `upgrade head` to `0007`, `downgrade base`, `upgrade head`: passed after fixing the `0005` table-name typo and the `0006` no-op downgrade.
- `ruff check backend`: **fails with 504 findings**; not yet resolved.
- Still NOT RUN: npm install (blocked on `cdn.sheetjs.com`), lint:apps, builds, JS tests re-run, Playwright, Postgres, `tools/smoke_e2e.py`, all module acceptance groups, external integrations, Android.

Full detail: `TEST_PHASE_REPORT.md`.
