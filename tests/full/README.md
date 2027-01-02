# Full end-to-end suite

Runs the real API on a new SQLite database with all four apps. SMS codes are read
from the API log, so nothing is sent. It never touches a hosted database.

    pip install -r backend/requirements.txt
    npm install
    npx playwright install chromium
    npm run test:full

In GitHub: Actions, "EduLink full end-to-end". The report is in the run's artifacts.

Files run in order and build on each other's data, so run the whole suite.

## Not covered
- Android: APK install, over-the-air screen updates, the back button, push notifications.
- Web update notice: needs two builds, one replacing the other.
- Anything needing an outside service: real SMS, Backblaze backups and restore,
  S3 (signing keys, APK builds), Cloudinary logo upload, DNS verification succeeding.
- One database per school (needs PostgreSQL), including erasing it on delete.
- Working offline and later syncing.
- Cover requests between two teachers, attendance correction requests, re-releasing results.
- Whether a screen looks right. Screenshots of every screen are saved for you to check.
