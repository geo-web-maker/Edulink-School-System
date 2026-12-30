# EduLink Android and web-bundle delivery operations

## Scope in this phase

The first Capacitor shell is the **Parent** app. It uses an immutable native configuration asset for school identity/API host/branding defaults, a native secure token store, and no native service-worker registration. Web-only OTA bundles can be published for parent, teacher, admin, and superadmin. The Teacher/Admin/Superadmin Capacitor shells are not enabled yet; teacher offline write/sync acceptance therefore remains pending.

The Parent native source artwork is in `apps/parent/resources/`: `icon.png`
(1024x1024) and `splash.png` (2732x2732). The Parent workspace pins `@capacitor/assets` 4.0.0. After installing the
workspace dependencies, run `npm run assets:parent:android` from the repository
root (equivalent to `capacitor-assets generate --android` in the Parent app). This generates the Android mipmap and
splash resources; no generated Android project was committed in this source
pass. The owner must approve the initial brand mark before release.

## Required backend configuration

- `OWNER_DOMAIN`: owner-controlled fallback domain suffix. EduLink fallback hosts are `api.<school-slug>.<OWNER_DOMAIN>`, `parent.<school-slug>.<OWNER_DOMAIN>`, `teacher.<school-slug>.<OWNER_DOMAIN>`, and `admin.<school-slug>.<OWNER_DOMAIN>`.
- `EDGE_DOMAIN`: edge target used in generated custom-domain CNAME instructions.
- `DOMAIN_TENANCY_ENFORCED=true` in production.
- `TRUSTED_PROXY_IPS`: comma-separated exact IP addresses of reverse proxies allowed to set `X-Forwarded-Host`.
- `S3_ENDPOINT`, `S3_REGION`, `S3_BUCKET_PRIVATE`, `S3_KEY`, `S3_SECRET`: private S3-compatible object storage for encrypted signing keys, APKs and web bundles.
- `KEY_ENCRYPTION_MASTER_KEY`: 32 random bytes, hex or URL-safe base64. Store only in the backend secret manager and offline recovery vault.
- `GITHUB_TOKEN`: repository token with minimum `actions:write` and `actions:read` permissions needed to inspect/dispatch the named workflows.
- `GITHUB_REPOSITORY=owner/repository`, `GITHUB_BRANCH=main`.
- `MOBILE_BUILD_TOKEN`: at least 32 random characters; shared only by backend and the Android workflow.
- `RELEASE_PUBLISH_KEY`: at least 32 random characters; shared only by backend and the web-bundle workflow.
- `MINIMUM_CLIENT_BUILD`: global minimum Android version code. Raise only after every affected school has a compatible, tested APK ready.
- `CLIENT_UPGRADE_URL`: optional browser fallback. Native APK installation requires a school-scoped signed URL and SHA-256 returned by the API; the app refuses an unverified native package.

The Superadmin app's production origin must be added to `ALLOWED_ORIGINS`. Capacitor's `https://localhost` and `capacitor://localhost` origins are accepted by the tenancy CORS layer. School app origins are accepted only when their `parent`, `teacher`, or `admin` domain is verified or is a valid EduLink-managed fallback.

## GitHub repository secrets

Set the following secrets before requesting a school build or publishing a web bundle:

- `EDULINK_CONTROL_API_URL` — base URL of the API service, without a trailing slash or `/api` suffix.
- `MOBILE_BUILD_TOKEN`
- `KEY_ENCRYPTION_MASTER_KEY`
- `S3_ENDPOINT`, `S3_REGION`, `S3_KEY`, `S3_SECRET`, `S3_BUCKET_PRIVATE`
- `RELEASE_PUBLISH_KEY`

The backend also needs its own `GITHUB_TOKEN`, `GITHUB_REPOSITORY` and `GITHUB_BRANCH` settings. The GitHub token must be able to dispatch `android-build.yml`. The build workflow validates the mobile token, key decryptability, S3 write access, GitHub token identity and workflow availability before it begins.

## School domain setup

1. In the school Admin app, open **Domains**.
2. Leave the domain blank to use the EduLink-managed fallback, or enter the school's root domain.
3. For a custom domain, publish the displayed TXT proof record and all four CNAME records (`api`, `parent`, `teacher`, `admin`) to the displayed edge targets.
4. Select **Verify DNS records**. The API marks domains verified only after the TXT token and all four CNAME targets resolve as expected.
5. Configure the hosting edge to preserve the incoming Host header or set `X-Forwarded-Host` only from an IP listed in `TRUSTED_PROXY_IPS`.

On-demand TLS certificate issuance at the edge is a hosting-provider configuration and was not executed here. DNS proof does not prove that edge TLS has been provisioned.

## Build a school's Parent APK

1. Ensure the school has a signing key. Enrollment creates one when `keytool`, the encryption master key and private object storage are available. Otherwise Superadmin > Schools > **Create key** can retry it.
2. In the school Admin app, open **Mobile apps** and select **Build parent Android app**.
3. The backend performs the preflight and dispatches `.github/workflows/android-build.yml` using `workflow_dispatch` inputs (`school_slug`, `app`, `version`, `build_id`). The authoritative build context is fetched from the backend; the submitted slug is not trusted as the source of tenant identity.
4. The workflow executes the fail-closed release gate, generates Android icon/splash resources from the Parent source assets, builds a debug APK for CI smoke testing, creates the signed release APK with the school's JKS, checks its signature, computes SHA-256, uploads it to private storage, and posts the checksum/fingerprint/size to the backend.
5. The Mobile apps page shows the build status. After completion, its download URL and QR code are short-lived; refresh the page to obtain a new URL.

The production API must run the Phase 2 migration before using these routes. APK signing requires a real Android SDK/JDK runner; this execution environment did not have those tools.

## Publish an OTA web bundle

1. Open GitHub Actions > **EduLink web bundle release**.
2. Choose one role app and optionally enter release notes.
3. The workflow asks the backend for the next `apk.a.b` version and compatible minimum native version code, runs the full release gate, builds without `VITE_API_URL` or `VITE_SCHOOL_SLUG`, zips the selected app's `dist` folder, uploads it to private storage with SHA-256 metadata and publishes the release record.
4. Native Parent apps check every 30 minutes and when resumed. They download over HTTPS, verify SHA-256, stage the bundle, and apply it after the app has been in the background for at least five minutes.
5. A new bundle is unconfirmed until the first route renders non-empty content and a signed-in app completes a successful API call. If that launch never confirms, the next native launch rolls back to the last good bundle and marks the bad version so it is not retried.

A deliberately broken bundle must only be tested on a dedicated test school/device, never on production users.

## 426 forced-upgrade behaviour

`X-Client-Build` carries the installed Android version code. When it is below `MINIMUM_CLIENT_BUILD`, the API returns 426 with a no-store response. If that school's compatible Parent APK exists, the API includes a short-lived same-school signed download URL and SHA-256. The native updater verifies the checksum and detects a same-package certificate mismatch before starting Android's installer. A different school has a different package ID and signing key; its APK is not an update for this installation.

Do not raise `MINIMUM_CLIENT_BUILD` globally until the update APK is available for every affected school and the full acceptance checklist is complete.

## Subscription reminder and communications workers

The school owner reminder worker sends idempotent 14-day and 3-day expiry
notices. Schedule it daily in the configured school timezone. The communications
worker processes queued notices and should run every minute. Provide workers
with the same protected environment as the API (do not assume they inherit its
process environment). For the default Uganda deployment, configure
`EDULINK_TIMEZONE=Africa/Kampala`. See the root
`README.md` for cron examples, worker retry behavior and the distinction
between a queued SMS and a provider-confirmed delivery.
