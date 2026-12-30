# EduLink role applications

This npm workspace builds four independent Vite applications:

- `apps/parent` — parent phone + SMS OTP access.
- `apps/teacher` — teacher phone + password + SMS OTP access.
- `apps/admin` — school-admin phone + password + SMS OTP access.
- `apps/superadmin` — superadmin username + password + SMS OTP access.

Each app has its own entry point, route imports, PWA manifest, and token/user
storage keys. Shared UI, auth, API, synchronisation and configuration code
lives under `packages/`.

Run `npm install` at the repository root, then `npm run build` there to build
all four apps. The root lockfile still needs to be generated and committed in a
network-enabled environment.
