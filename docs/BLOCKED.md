# BLOCKED

> **Update 2026-12-21 (verification pass).** Backend dependencies were installed and
> the backend gates executed: pytest 89/89 pass, Alembic 0001→0007 upgrade and
> downgrade/upgrade pass on SQLite, two migration bugs fixed. Ruff fails (504
> findings), npm is blocked (`cdn.sheetjs.com` unreachable), and Postgres, smoke,
> browser, Android and module acceptance are still not run. See
> `TEST_PHASE_REPORT.md`. Where older text below says pytest or Alembic is
> blocked or not run, this note supersedes it; older P0 "PARTIAL" cards keep
> their status until the remaining gates pass.


| Area | What could not be verified | Exact environment limitation | What is needed |
|---|---|---|---|
| Phase 0 backend suite | RESOLVED 2026-12-21 | Dependencies installed; `python -m pytest -q backend/tests scripts/tests` passes 89/89. | Expand endpoint-level coverage (see `TEST_PHASE_REPORT.md`). |
| Phase 0/1 Alembic | PARTIAL 2026-12-21 | SQLite upgrade head, downgrade base and re-upgrade pass after fixing 0005/0006 downgrades. Postgres still not run. | Run the same chain on the target Postgres version. |
| Ruff | FAILING 2026-12-21 | `ruff check backend` runs and reports 504 findings (438 E701/E702 style, 51 unused imports, others). | Decide policy: `ruff --fix` plus formatting, or relax E701/E702 in `pyproject.toml`. |
| Phase 1 npm install / lockfile | BLOCKED 2026-12-21 | `npm install` fails: `ENOTFOUND cdn.sheetjs.com` (the `xlsx` tarball host is unreachable from the sandbox). | Run `npm install` where cdn.sheetjs.com resolves; commit `package-lock.json`. |
| Phase 1 lint/build | ESLint and four Vite/PWA builds | npm dependencies not installed; Vite/ESLint missing. | Run `npm run lint:apps` and `npm run build` after install. |
| Phase 1 browser gate | Login/theme tests and screenshots | Playwright package and Chromium are not installed. | `npx playwright install chromium && npm run test:e2e`; inspect saved screenshots. |
| Phase 1 API/security | New role audiences, dual-role session split and one-time impersonation exchange | Tests are authored but backend runtime dependencies unavailable. | Run Pytest plus manual seeded-account flows in a running API. |
| Phase 1 human visual review | Every page at both themes and desktop/mobile sizes | No interactive browser/device review performed. | Owner captures and reviews the screenshots described in `OWNER_VERIFY.md`. |
| Remote CI | GitHub Actions workflow | No remote repository runner or credentials available from this session. | Push the branch and confirm both CI jobs pass. |
| Production integration | Postgres, SMS, cross-origin URLs, storage, PDF and CORS | Requires deployed service configuration/provider credentials. | Owner configures and verifies exact deployment origins, real SMS and production DB. |
| Phase 2 Android build/device verification | Android APKs cannot be compiled, signed or installed in this environment. | Android SDK, `sdkmanager`, `apksigner`, Gradle and `adb` are unavailable; no Android device, GitHub runner, signing secrets or S3 credentials are connected. | Run the authored Android workflow on GitHub with configured secrets, then complete the owner acceptance table in `OWNER_VERIFY.md`. |
| Phase 2 backend/runtime verification | Backend tests cannot collect. | `ModuleNotFoundError: No module named 'sqlmodel'`; full Python dependencies are not installed. | Install backend requirements in a clean environment, run `python -m pytest -q backend/tests scripts/tests`, and execute Alembic migrations. |
| Phase 2 web builds/browser acceptance | Four app builds and Playwright browser checks were not run. | Workspace `node_modules` absent; Vite/ESLint/Playwright packages and Chromium not installed; no npm lockfile. | Run `npm install`, generate/commit `package-lock.json`, run lint/build/Playwright and the release gate. |
| Phase 2 infrastructure checks | DNS/TLS, private storage, encrypted backup restore, live OTA, 426 forced upgrade. | No owner domain/edge provider, production S3, GitHub secrets, deployed API or physical devices. | Configure production infrastructure and run the documented acceptance checklist. |
| Repository commits | Root-level Git commits | Extracted root does not contain `.git`; nested frontend Git history was left intact. | Owner supplies/initializes intended root Git repository. |

The owner explicitly authorized continuing into Phase 1 and Phase 2 while earlier tests remain pending, and stated they will run the tests. The gates above remain open until those test results are
reviewed; the implementation does not imply a passed verification.


## Current completion-pass qualification (2026-12-21)

The previously deferred M01–M15 modules have source implementations and role
app workspaces in this handoff. They are not listed as production-ready because
the test/runtime gates below are unresolved. The following remain explicit
release blockers:

- `sqlmodel` and the backend runtime requirements are absent, so backend
  pytest, Alembic CLI and API smoke tests cannot execute in this sandbox.
- Vite/ESLint/Playwright workspace dependencies are absent and no lockfile was
  generated because npm registry access was unavailable. Four-app builds and
  browser acceptance are not verified.
- Postgres, private object storage, EgoSMS, FCM, production domains/TLS and
  GitHub release secrets are not connected. Fees/receipt PDFs, notice dispatch,
  subscriptions and OTA must be verified against the intended services.
- The actual official UNEB workbook/template has not been supplied. Template
  recognition and candidate readiness are present, but export must stay off.
- Android SDK, `apksigner`, GitHub runner signing secrets and real devices are
  unavailable. Parent APK/device/OTA acceptance remains NOT RUN; other native
  role shells remain gated.
- PWA icons and Parent Android source icon/splash artwork have been generated and are covered by source tests; owner brand approval and generated Android mipmap/splash review remain pending.

No item above has been silently marked as passing. See `OWNER_VERIFY_FINAL.md`
for the exact owner evidence required.
