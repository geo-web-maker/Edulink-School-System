# STATE

> **Update 2026-12-21 (verification pass).** Backend dependencies were installed and
> the backend gates executed: pytest 89/89 pass, Alembic 0001→0007 upgrade and
> downgrade/upgrade pass on SQLite, two migration bugs fixed. Ruff fails (504
> findings), npm is blocked (`cdn.sheetjs.com` unreachable), and Postgres, smoke,
> browser, Android and module acceptance are still not run. See
> `TEST_PHASE_REPORT.md`. Where older text below says pytest or Alembic is
> blocked or not run, this note supersedes it; older P0 "PARTIAL" cards keep
> their status until the remaining gates pass.

Last updated: 2026-12-21 by GPT-6

## Phase decision note

The owner explicitly authorized proceeding to Phase 1 and then Phase 2 while they complete testing. Phase 0 remains `PENDING OWNER TESTS`; Phase 1 remains `PENDING OWNER VERIFICATION`; Phase 2 source implementation is present but `PENDING OWNER BUILD, INFRASTRUCTURE AND DEVICE ACCEPTANCE`. This is a documented exception to the normal phase exit gates, not a claim that any earlier or later gate passed.

## Phase 0 baseline and current status

The prior full check attempt stopped during dependency installation because
the sandbox could not resolve the Python package index. The original notes
and output remain in `EXECUTION_REPORT.md` and `CHECK_REPORT.md`.

| Card | Status | Detail |
|---|---|---|
| P0-1 | PARTIAL | Parent ownership checks added for JSON results, report-card PDFs and fees; regression tests are authored but require owner runtime execution. |
| P0-2 | PARTIAL | Root backend startup instructions use `uvicorn backend.main:app`; clean-machine startup not verified. |
| P0-3 | PARTIAL | Environment templates and ignore rules are added; fresh clean install/start not verified. |
| P0-4 | PARTIAL | Initial migration for 18 original model tables and follow-on staff-role/grant migrations exist; direct SQLite operations on initial migration passed, Alembic CLI and Postgres remain unverified. |
| P0-5 | PARTIAL | Backend test suite authored; test collection requires SQLModel, which is unavailable in this environment. |
| P0-6 | PARTIAL | First-login/reset changes and tests authored; backend runtime and browser password flows remain unverified. |
| P0-7 | DONE (source review) | Documentation corrected to reflect existing auth and known gaps. |
| P0-8 | PARTIAL | Development-only seed route/startup and related notes reviewed; exact dependency/runtime verification still pending. |

## Phase 1 implementation status

| Card | Status | Detail |
|---|---|---|
| P1-1 Workspace/apps | PARTIAL — source present | Four role apps and shared workspace packages exist. Separate production builds have not run because dependencies could not be installed. Root package-lock is absent; npm lockfile generation timed out due registry access. |
| P1-2 Route separation | PARTIAL — source present | Existing parent, teacher, admin and superadmin routes are now app-specific imports. Runtime navigation and bundle content have not been inspected in built assets. |
| P1-3 Audience auth | PARTIAL — source/tests present | Role-specific auth endpoints, `aud` claims, current permission checks, dual-role flags, migration, one-time impersonation exchange and backend regressions are authored. Pytest and Alembic CLI have not run. |
| P1-4 Theme/branding | PARTIAL — source/tests present | system/light/dark support, per-role/user preference, readable brand palette, light PDF surface and JS/Python tests added. JS tests pass; browser rendering/PDF integration require owner testing. |
| P1-5 Mobile shells | PARTIAL — source present | Responsive shells, mobile bottom tabs/More sheet, safe areas, 100dvh, 44px controls and 16px form controls are implemented. Human review across all pages/devices remains outstanding. |
| P1-6 CI/test gates | PARTIAL — source present | GitHub Actions workflow and Playwright login/theme screenshots are authored. No remote CI run or browser run is available here. |
| P1-7 Offline account isolation | PARTIAL — source/tests present | IndexedDB is scoped by role, school and signed-in identity; sync requests pin the original token and stop on account switch. Queue-isolation unit tests pass, but IndexedDB/browser/API behavior needs owner end-to-end verification. |

## Phase 2 implementation status

| Card | Status | Detail |
|---|---|---|
| P2-1 Parent Capacitor shell | PARTIAL — source/workflow present | Parent Capacitor configuration, Android manifest/network/file-provider overrides and generated native plugins are authored. APK compilation and device launch are NOT RUN because Android SDK/Gradle/adb are unavailable. |
| P2-2 Immutable native identity and secure token storage | PARTIAL — source/tests present | School/app identity is generated from the authoritative backend build context and embedded in `native-config.json`; Android persists it outside OTA files. Native bearer tokens use the Capacitor secure-storage plugin; browser token storage remains web-only. Native build explicitly disables PWA/service-worker generation. Physical-device validation is NOT RUN. |
| P2-3 Verified-host tenancy | PARTIAL — source/tests present | Verified API Host maps the tenant; trusted forwarded hosts require exact trusted proxy IPs; API request body school IDs cannot override resolved tenant. Owner-hosted build/bundle control-plane paths are exempt and have service/release keys or public rate-limited signed bundle delivery. Pytest unavailable; NOT RUN. |
| P2-4 Domains and fallback | PARTIAL — source/UI present | Admin DNS setup and TXT + four CNAME checks, plus EduLink-managed fallback hostnames. Edge TLS issuance/provisioning is owner/provider-side and NOT RUN. |
| P2-5 Signing-key vault | PARTIAL — source/docs present | Per-school RSA-2048 JKS generation, AES-GCM encryption, private object storage, encrypted credentials, superadmin backup/restore UI/API, actual restored-JKS fingerprint verification, and `RESTORE_KEYS.md`. No live storage backup/restore drill or two-school signed APK comparison was run. |
| P2-6 Build orchestration | PARTIAL — source/workflows present | Admin can request only a Parent APK for its own school; superadmin sees all; preflight checks key decryptability, storage writability and GitHub workflow access; workflow dispatch builds debug/release artifacts; Admin Mobile apps page exposes short-lived links and QR codes. Workflow NOT RUN. |
| P2-7 OTA bundles and rollback | PARTIAL — source/workflows present | One school-neutral bundle workflow per role, private upload, SHA-256 verification, short-lived signed URL, compatibility floor, 30-minute/resume checking, five-minute background apply and rendered-route/authenticated-API confirmation with native rollback on next launch. Real-device good/broken/blank tests NOT RUN. |
| P2-8 Versioning/426 | PARTIAL — source present | `apk.a.b` version docs/API, native version header, no-store 426, same-school signed APK URL and SHA-256 when available. Production minimum-version exercise NOT RUN. |
| P2-9 Release gate | PARTIAL — source/workflow present | Fail-closed release script runs backend and scripts tests, UI and Phase 2 tests, all app builds and Playwright. It is wired into Android and web-bundle workflows. Full gate NOT RUN due missing dependencies. |
| P2-10 Device acceptance | NOT RUN — owner required | Checklist is prepared. No Android device was available. Teacher APK/offline marks workflow is deferred until a Teacher native shell is started after Parent acceptance. |

## Checks run in this environment (earlier Phase 2 pass; see the final re-run below)

| Check | Result | Notes |
|---|---|---|
| `python -m compileall -q backend` | PASS | Backend, migration and test Python syntax compiled. |
| Node `--check` for project `.js` files | PASS | 40 JavaScript files; this does not parse JSX. |
| JSON parse of workspace package manifests | PASS | Root and workspace `package.json` manifests parsed. |
| Relative import scan under `apps/` and `packages/` | PASS | All scanned relative JS/JSX imports resolve to a local file/index candidate. |
| `npm run test:ui` | PASS | 20/20 tests pass: palette contrast/fallbacks, independent token storage, role config uniqueness, role/school/account-scoped offline DB naming and account-switch-safe queue draining. |
| Backend pure branding helper checks | PASS | Colour normalization and WCAG AA foreground selection passed against the difficult-colour set. |
| Direct Alembic Operations simulation for 0002/0003 | PASS (isolated schema) | Staff role mapping, impersonation grant table/index creation, and downgrade were exercised on a minimal SQLite schema; this is not the full application migration chain. |
| `pytest -q backend/tests` | NOT RUN | `ModuleNotFoundError: No module named 'sqlmodel'`. |
| `node --test scripts/tests/*.test.mjs` | PASS | 8/8 Phase 2 Android/native source tests pass. |
| `python -m pytest -q scripts/tests` | PASS | 2/2 native config tests pass. |
| `python -m compileall -q backend scripts` | PASS | Python backend and release-script syntax compilation. |
| GitHub workflow YAML parsing | PASS | All three CI/Android/web-bundle workflows parse with PyYAML. |
| `alembic upgrade head` | NOT RUN | SQLModel unavailable when Alembic loads backend metadata. |
| Ruff | NOT RUN | `ruff` is not installed. |
| npm dependency install / lockfile | BLOCKED | Offline lock attempt reports `ENOTCACHED`; networked lock attempt timed out. No root `package-lock.json` produced. |
| `npm run lint:apps` | NOT RUN | npm dependencies (ESLint) are not installed. |
| Four Vite app builds | NOT RUN | Vite and PWA dependencies not installed. |
| Playwright browser suite | NOT RUN | Playwright package/browser not installed. |
| GitHub Actions CI | NOT RUN | No remote runner/credentials are available from this environment. |
| Manual phone/desktop screen review | PENDING OWNER | No real browser session or device screenshots available. |
| Postgres, real SMS, Android | PENDING OWNER / LATER PHASE | External services/devices and credentials required. |

## Known decisions and risks

- One staff identity may have both `can_teach` and `is_admin`; each gets a
  separate audience-scoped session. The old `role` column is migrated to
  these flags. A downgrade cannot represent both flags and maps dual-role
  records to admin, as documented in migration `0002_staff_role_flags.py`.
- Legacy `/api/teacher/*` staff auth endpoints remain for one release; the new
  apps use `/api/teacher/auth/*` and `/api/admin/auth/*`.
- Superadmin-to-admin cross-origin session transfer uses a random two-minute
  single-use handoff code stored as a digest. It is passed in a URL fragment,
  not sent in the initial admin page request, then removed from browser history
  before exchange. Owner must confirm deployed admin URL, CORS origins, expiry
  and replay rejection.
- Authenticated API responses are intentionally not added to generic
  service-worker caches. Offline IndexedDB names are scoped by role, school
  and signed-in account; queued writes stay with their account across
  sign-out. Each sync drain pins its Authorization header to the captured
  session and stops when the token changes. Offline behavior still needs
  end-to-end validation.
- IndexedDB content is account-isolated but not encrypted at rest in web
  browser storage. Verify shared-device handling and consider retention/clear
  controls before production use.
- The four PWAs are configured with root-relative routes and root PWA scope.
  Deploy them on separate origins/hostnames. Hosting them under different
  paths on one origin needs additional Vite base, router basename and PWA
  scope work; it is not implemented in this phase.
- A root `package-lock.json` could not be generated here. Direct top-level
  package versions are pinned in workspace manifests, but transitive versions
  are not locked until the owner runs `npm install` in a networked environment
  and commits the lockfile.
- Root extraction has no `.git`; nested `frontend/.git` was preserved and not
  reset. Root-level commits could not be created.

## Current next steps

1. Owner completes Phase 0 verification commands in `OWNER_VERIFY.md`.
2. Owner installs workspace deps, creates/commits `package-lock.json`, and
   passes Phase 1 lint/unit/build/Playwright gates.
3. Owner tests teacher-only/admin-only/dual-role access, audience mismatch,
   session revocation and one-time impersonation exchange against a seeded API.
4. Owner reviews all screens at both themes and phone/desktop sizes and
   captures visual evidence; automated login smoke screenshots alone are not
   a full visual pass.
5. Complete the Phase 2 build/infrastructure/device checklist in `OWNER_VERIFY.md`.
6. The M01–M15 modules have since been implemented in source; remaining acceptance is listed in `OWNER_VERIFY_FINAL.md`. The other three Capacitor shells remain gated until Parent Android and teacher offline acceptance are reviewed.


## Current completion pass — 2026-12-21

The sections above preserve the historical Phase 0–2 execution state. The
remaining school modules have since been implemented in source in the
`09_MASTER_RUNBOOK.md` order: M15, M12, M01–M05, M08, M06–M07, M09–M10,
M11 and M13–M14. See `COMPLETION_REPORT.md` for the actual touched areas and
`OWNER_VERIFY_FINAL.md` for the owner acceptance sequence.

Recent source changes in this pass include:

- Teacher marks grid reads active profile components and enforces class/subject
  assignment; paste and SheetJS file import produce an explicit preview and
  are persisted only after Save.
- UNEB candidate setup and teacher component scoring are assignment-scoped;
  non-finite scores are rejected. Confirmed workbook mappings are normalized
  correctly in the UI. Export remains blocked pending a real official template.
- Published parent/report-card history resolves from frozen release snapshots
  so a later class change does not erase previous results.
- Fee ledger/receipts, timetable/cover, attendance/corrections, discipline,
  communications, analytics/report jobs, staff page permissions/audit and
  subscription/billing workspaces are available in the role apps.
- Admin navigation now reflects the effective staff page-access map and plan
  features; the access-map endpoint is readable even when dashboard access is
  intentionally off, but still requires an admin role.
- Subscription expiry reminders use unique claim records, stale-claim recovery,
  14-/3-day catch-up windows, 3-day priority and the configured deployment
  calendar date.
  `EDULINK_TIMEZONE` defaults to `Africa/Kampala`.
- Migration `0007_subscription_expiry_notices` persists the reminder ledger.

### Latest source checks

| Check | Result | Qualification |
|---|---|---|
| `npm run test:ui` | PASS — 20/20 | Node-only source tests; includes PWA and native asset checks; no app bundle built. |
| `npm run test:phase2` | PASS — 8/8 | Native helper/source tests; no APK built. |
| `python -m compileall -q backend` | PASS | Python syntax only; imports/runtime not exercised. |
| JSX/TSX syntax transpilation | PASS — 68 files | TypeScript transpile syntax check only, not a Vite type/build check. |
| `node --check` JavaScript scan | PASS — 37 files | Latest scoped scan; parse check only. |
| Backend pytest | BLOCKED | `sqlmodel` is not installed in this runtime. |
| Four-app production build | BLOCKED | Workspace dependencies are not installed (`vite: not found`). |
| Alembic CLI / Postgres | NOT RUN | Backend dependencies and target DB are unavailable. |
| Playwright / real SMS / PDFs / Android / OTA | NOT RUN | Browser, provider secrets, storage, Android SDK and devices unavailable. |

### Release status and explicit limits

All module code is delivered as source, not certified for production. Phase 0,
Phase 1, Phase 2 and each module acceptance gate remain pending owner tests.
Only Parent has a Capacitor shell; other native shells remain gated. Push
notifications are disabled; SMS only counts as delivered on provider
confirmation. UNEB export stays disabled until the actual official workbook is
provided and validated. PWA icons now have generated EduLink artwork; owner approval remains pending.

### Final independent verification re-run — 2026-12-21

| Check | Result | Qualification |
|---|---|---|
| `npm run test:ui` | PASS — 20/20 | Node-only tests, including role app asset checks; no app build. |
| `npm run test:phase2` | PASS — 8/8 | Native/source tests; no APK. |
| `python -m pytest -q scripts/tests` | PASS — 2/2 | Native configuration tests only. |
| `python -m compileall -q backend scripts` | PASS | Syntax compilation only. |
| JSX/TSX transpile syntax scan | PASS — 68 files, zero diagnostics | Does not typecheck or resolve dependencies. |
| JavaScript syntax scan | PASS — 37 files, zero errors | Latest scoped `node --check` scan. |
| Relative app/package imports | PASS — 137 checked, zero missing local targets | Static path scan only. |
| Workspace JSON and workflow YAML | PASS | All package manifests and three GitHub Actions workflows parsed. |
| Backend pytest | BLOCKED | SQLModel is not installed; collection stops before tests. |
| Four-app Vite build | BLOCKED | Vite is not installed; no production bundle output. |

### Test coverage qualification

There are 67 backend pytest test functions, but the backend suite does not yet
cover every endpoint and rule across M01–M15. See the test coverage note in
`COMPLETION_REPORT.md` and the warning at the start of the module matrix in
`OWNER_VERIFY_FINAL.md`. Add the missing endpoint-level tests as the owner
restores a dependency-enabled test environment; do not equate a feature
workspace or a written acceptance row with test coverage.

**CONTINUE FROM:** Owner runs the final acceptance checklist in
`OWNER_VERIFY_FINAL.md`, resolves every runtime/build/migration failure, then
completes Parent Android acceptance before authorizing additional native role
shells.


## Final artwork/source validation update — 2026-12-21

- Generated non-placeholder EduLink book/link PWA artwork for Parent, Teacher,
  Admin and Superadmin: 192x192/512x512 PNG, scalable SVG and 180x180 Apple
  touch icon. Shared PWA manifests now declare PNG any/maskable icons.
- Added Parent Android source artwork (`resources/icon.png` 1024x1024 and
  `resources/splash.png` 2732x2732), pinned the Capacitor asset generator and
  wired it into Android CI after `cap add android`.
- Added asset tests. `npm run test:ui` now passes 20/20;
  `npm run test:phase2` passes 8/8; `python -m pytest -q scripts/tests` passes
  2/2; `python -m compileall -q backend scripts` passes.
- JSX/TSX syntax scan passes 68 files with zero diagnostics; JavaScript parse
  scan passes 37 files with zero errors.
- Artwork owner approval, Capacitor asset generation, backend runtime, full app
  builds, browser/device, integration and deployment gates remain pending.
