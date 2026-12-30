# EduLink app and web-bundle versions

EduLink uses the version shape `<apk-generation>.<web-minor>.<web-patch>`, for example `1.0.7`.

| Part | Meaning | When it changes |
|---|---|---|
| `apk-generation` | Android native shell generation | A Parent APK build succeeds and is published. A failed build does not advance it. |
| `web-minor.web-patch` | School-neutral web updates compatible with that APK generation | Each published web release advances the counter. It starts at `0.0` for a new APK generation. |

Expected sequence: `1.0.0` (first APK), `1.0.1`, `1.0.2`, …, `1.0.99`, `1.1.0`, …, then `2.0.0` (next APK generation) and `2.0.1` (first web update for it).

Before an APK has been published, the first web release is `0.0.1`. The backend owns version allocation; operators must not create their own versions or tags.

## Android Parent APK workflow

A school administrator requests a Parent build from Admin → Mobile apps. The API scopes the request to that administrator's school, runs signing-key/storage/GitHub preflight checks, creates a `MobileBuild` record and dispatches `.github/workflows/android-build.yml` using `workflow_dispatch` inputs:

- `school_slug`
- `app` (currently `parent` only)
- `version`
- `build_id` (internal build-record correlation)

The workflow obtains the authoritative school identity and version from the backend build context. It does not use tags per school. Each school has a distinct application ID and JKS certificate. The APK is SHA-256 verified and the build record stores its artifact path, checksum, size, version code and certificate fingerprint.

## Web updates

`.github/workflows/web-bundle-release.yml` publishes one school-neutral web bundle per role app (Parent, Teacher, Admin or Superadmin). It asks the API for the next `apk.a.b` version and the minimum native version code, builds without a school slug or fixed API URL, zips the app's `dist` directory, uploads it to private object storage and asks the backend to validate the checksum before publishing an active release.

A native Parent installation checks for a compatible update every 30 minutes and on resume. It downloads from a short-lived signed URL, verifies SHA-256, stages the bundle and applies it after the app has been in the background for at least five minutes. The bundle is not marked good until the first route renders non-empty content and, for signed-in sessions, a protected API call succeeds. If that launch does not confirm, the next native launch restores the previous known-good bundle and records the bad version so it is not retried.

## Forced native upgrade

The native Parent client sends its Android `versionCode` as `X-Client-Build`. When it is below `MINIMUM_CLIENT_BUILD`, the API returns HTTP 426 with `Cache-Control: no-store`. When a compatible APK for that same school is published, the response includes a short-lived signed APK URL and SHA-256. Native installation requires HTTPS and a valid 64-character checksum. Do not raise the global minimum until every affected school has a compatible, tested APK available.

## Current scope and status

Only the Parent Capacitor shell is enabled in this phase. Teacher, Admin and Superadmin continue as web/PWA apps; their school-neutral OTA web releases can be published independently. The build workflows are authored, but no Android APK or OTA release was built from this execution environment. Owner signing, Android build, CI and device acceptance remain pending; see `OWNER_VERIFY.md` and `docs/ANDROID_RELEASE.md`.
