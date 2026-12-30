#!/usr/bin/env python3
"""EduLink backend smoke test: end to end, over HTTP, failure tolerant.

Run the backend first (dev mode, SQLite, from the repo ROOT, as a package):
    cd <repo-root>
    export SECRET_KEY=testsecret ENVIRONMENT=development DATABASE_URL=sqlite:////tmp/edulink_smoke.db
    rm -f /tmp/edulink_smoke.db
    uvicorn backend.main:app --port 8765 &
Then:
    python tools/smoke_e2e.py                 # env: BASE_URL, SMOKE_DB
    python tools/smoke_e2e.py --report out.json

Design rules (so one hiccup never stops the run):
  * Every check runs inside its own try/except. A crash is a FAIL for that
    check only. The run always reaches the summary.
  * A check that needs something an earlier check should have produced is
    SKIPPED (not failed, not crashed) with the reason "needs <key>".
  * HTTP calls retry twice on connection errors and 5xx, to ride out slow
    starts and flaky sandboxes. A 4xx is never retried.
  * Checks are in groups:
      core    The original checks. Phase 0 gate = every core check PASS.
      extra   Added coverage (password flows, token misuse). Must not FAIL
              once Phase 0 is done. SKIP is allowed only with a stated reason.
      phase2  Informational. Expected to FAIL until Phase 2 (Capacitor CORS
              origins, minimum version endpoint). Never affects the exit code.

Exit code: 0 when no core and no extra check is FAIL. 1 otherwise.
The summary lists every FAIL and SKIP with its reason. Paste it into STATE.md.

OTPs are read from the SQLite table `otpstore` (the dev SMS sender sends nothing),
so use a FRESH database each run.
"""
import argparse
import json
import os
import sqlite3
import sys
import time
import traceback

import httpx

BASE = os.getenv("BASE_URL", "http://localhost:8765")
DB = os.getenv("SMOKE_DB", "/tmp/edulink_smoke.db")

ap = argparse.ArgumentParser()
ap.add_argument("--report", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "last_report.json"))
ARGS, _ = ap.parse_known_args()

client = httpx.Client(base_url=BASE, timeout=30)
RESULTS = []   # (group, name, status, detail)
STATE = {}     # values produced by checks, for later checks


class Skip(Exception):
    pass


def http(method, url, **kw):
    """HTTP with two retries on connection errors and 5xx. Never raises for a status code."""
    last = None
    tries = int(os.getenv("SMOKE_RETRIES", "2")) + 1
    for attempt in range(tries):
        try:
            r = client.request(method, url, **kw)
            if r.status_code >= 500 and attempt < tries - 1:
                time.sleep(0.8 * (attempt + 1))
                continue
            return r
        except httpx.TransportError as e:
            last = e
            time.sleep(0.8 * (attempt + 1))
    raise RuntimeError(f"connection failed after retries: {last}")


def need(*keys):
    missing = [k for k in keys if STATE.get(k) is None]
    if missing:
        raise Skip("needs " + ", ".join(missing))


def check(group, name):
    """Decorator. The function returns True/False or (bool, detail). Raising Skip skips."""
    def wrap(fn):
        try:
            out = fn()
            ok, detail = out if isinstance(out, tuple) else (out, "")
            status = "PASS" if ok else "FAIL"
        except Skip as s:
            status, detail = "SKIP", str(s)
        except Exception as e:  # a crash is a FAIL for this check only
            status = "FAIL"
            detail = f"{type(e).__name__}: {e}"
            if os.getenv("SMOKE_TRACE"):
                detail += "\n" + traceback.format_exc()
        RESULTS.append((group, name, status, str(detail)[:300]))
        print(f"{status:4} [{group}] {name}" + (f"   -> {detail}" if status != "PASS" and detail else ""))
        return fn
    return wrap


def otp(phone):
    row = sqlite3.connect(DB).execute(
        "select otp from otpstore where phone=? and used=0 order by id desc limit 1", (phone,)).fetchone()
    if not row:
        raise RuntimeError(f"no unused OTP stored for {phone}")
    return row[0]


def staff_login(phone, password, school_id):
    r = http("POST", "/api/teacher/login", json={"phone": phone, "password": password, "school_id": school_id})
    if r.status_code != 200:
        raise RuntimeError(f"login step 1 gave {r.status_code}: {r.text[:80]}")
    r2 = http("POST", "/api/teacher/verify-2fa", json={"pending_token": r.json()["pending_token"], "otp": otp(phone)})
    if r2.status_code != 200 or "token" not in r2.json():
        raise RuntimeError(f"login step 2 gave {r2.status_code}: {r2.text[:80]}")
    return {"Authorization": "Bearer " + r2.json()["token"]}


def bearer(key):
    need(key)
    return STATE[key]


# --------------------------------------------------------------------------- setup
@check("core", "health endpoint")
def _():
    r = http("GET", "/api/health")
    return r.status_code == 200, r.text[:80]


@check("core", "dev seed")
def _():
    r = http("POST", "/api/dev/seed")
    if r.status_code == 200:
        STATE["sid"] = r.json()["school_id"]
        STATE["scheme"] = r.json()["grading_scheme_id"]
    return r.status_code == 200, f"{r.status_code} {r.text[:100]}"


# --------------------------------------------------------------------------- teacher
@check("core", "teacher logs in (password + OTP)")
def _():
    need("sid")
    STATE["T"] = staff_login("+256700000010", "teacher-pass-123", STATE["sid"])
    return True


@check("core", "wrong password is rejected (401)")
def _():
    need("sid")
    r = http("POST", "/api/teacher/login", json={"phone": "+256700000010", "password": "wrong", "school_id": STATE["sid"]})
    return r.status_code == 401, r.status_code


@check("core", "teacher lists class students")
def _():
    r = http("GET", "/api/teacher/students/S4 Blue", headers=bearer("T"))
    return r.status_code == 200 and len(r.json()["students"]) >= 3, r.text[:100]


MARKS_BODY = {"class_name": "S4 Blue", "term": "Term 1", "year": 2026,
              "marks": [{"student_id": 1, "mark": 78}, {"student_id": 2, "mark": 55}, {"student_id": 3, "mark": 40}]}


@check("core", "teacher submits marks")
def _():
    r = http("POST", "/api/teacher/submit-marks", headers=bearer("T"), json=MARKS_BODY)
    return r.status_code == 200, r.text[:100]


@check("core", "stale base_version gives 409 conflict")
def _():
    r = http("POST", "/api/teacher/submit-marks", headers=bearer("T"), json={**MARKS_BODY, "base_version": 99})
    return r.status_code == 409, r.status_code


# --------------------------------------------------------------------------- admin
@check("core", "admin logs in (password + OTP)")
def _():
    need("sid")
    STATE["A"] = staff_login("+256700000020", "admin-pass-123", STATE["sid"])
    return True


@check("core", "teacher token is forbidden on admin routes (403)")
def _():
    r = http("GET", "/api/admin/dashboard", headers=bearer("T"))
    return r.status_code == 403, r.status_code


@check("core", "admin dashboard")
def _():
    return http("GET", "/api/admin/dashboard", headers=bearer("A")).status_code == 200


@check("core", "admin sees the submission")
def _():
    r = http("GET", "/api/admin/submissions", headers=bearer("A"))
    subs = r.json().get("submissions", []) if r.status_code == 200 else []
    if subs:
        STATE["sub_id"] = subs[0]["id"]
    return len(subs) == 1, f"{len(subs)} submissions"


@check("core", "admin approves")
def _():
    need("sub_id")
    return http("POST", f"/api/admin/submissions/{STATE['sub_id']}/approve", headers=bearer("A")).status_code == 200


@check("core", "admin releases results")
def _():
    r = http("POST", "/api/admin/results/release", headers=bearer("A"),
             json={"class_name": "S4 Blue", "term": "Term 1", "year": 2026})
    return r.status_code == 200, r.text[:100]


@check("core", "admin creates student")
def _():
    r = http("POST", "/api/admin/students", headers=bearer("A"),
             json={"name": "New Kid", "class_name": "S4 Blue", "parent_phone": "+256700000009"})
    return r.status_code == 200, r.text[:100]


@check("core", "admin creates teacher")
def _():
    r = http("POST", "/api/admin/teachers", headers=bearer("A"),
             json={"name": "T2", "subject": "Physics", "phone": "+256700000030"})
    if r.status_code == 200:
        STATE["created_teacher_resp"] = r.json()
    return r.status_code == 200, r.text[:100]


@check("core", "grading engine: CA70 exam80 -> 78% B")
def _():
    need("scheme")
    r = http("POST", "/api/admin/grading-schemes/grade", headers=bearer("A"),
             json={"scheme_id": STATE["scheme"], "component_scores": {"CA": 70, "exam": 80}})
    return r.status_code == 200 and r.json().get("percent") == 78.0 and r.json().get("label") == "B", r.text[:120]


@check("core", "UNEB completeness")
def _():
    r = http("GET", "/api/admin/uneb/completeness", headers=bearer("A"),
             params={"class_name": "S4 Blue", "subject": "Mathematics", "term": "Term 1", "year": 2026})
    return r.status_code == 200, r.status_code


@check("core", "UNEB template fingerprint")
def _():
    r = http("POST", "/api/admin/uneb/template/identify", headers=bearer("A"),
             json={"sheet_name": "S", "headers": ["Candidate No", "Name", "Maths"]})
    return r.status_code == 200 and "fingerprint" in r.json(), r.text[:100]


# --------------------------------------------------------------------------- parent
@check("core", "parent logs in (phone + OTP)")
def _():
    need("sid")
    http("POST", "/api/parent/request-otp", json={"phone": "+256700000001", "school_id": STATE["sid"]})
    r = http("POST", "/api/parent/verify-otp",
             json={"phone": "+256700000001", "school_id": STATE["sid"], "otp": otp("+256700000001")})
    if r.status_code == 200:
        STATE["P"] = {"Authorization": "Bearer " + r.json()["token"]}
    return r.status_code == 200, r.text[:100]


@check("core", "parent sees exactly their own child")
def _():
    r = http("GET", "/api/parent/children", headers=bearer("P"))
    return r.status_code == 200 and len(r.json()["children"]) == 1, r.text[:100]


@check("core", "parent reads own child's published results")
def _():
    r = http("GET", "/api/parent/results/1", headers=bearer("P"))
    return r.status_code == 200 and r.json().get("published") is True, r.text[:100]


@check("core", "parent downloads own child's PDF")
def _():
    r = http("GET", "/api/parent/results/1/pdf", headers=bearer("P"))
    return r.status_code == 200 and r.headers.get("content-type", "").startswith("application/pdf"), r.status_code


# Ownership (SECURITY). Fails on the original code until task P0-1 is done.
@check("core", "parent cannot read another family's child: results")
def _():
    return http("GET", "/api/parent/results/3", headers=bearer("P")).status_code == 403


@check("core", "parent cannot read another family's child: pdf")
def _():
    return http("GET", "/api/parent/results/3/pdf", headers=bearer("P")).status_code == 403


@check("core", "parent cannot read another family's child: fees")
def _():
    return http("GET", "/api/parent/fees/3", headers=bearer("P")).status_code == 403


# --------------------------------------------------------------------------- superadmin
@check("core", "superadmin logs in (password + OTP)")
def _():
    r = http("POST", "/api/superadmin/login", json={"username": "superadmin", "password": "superadmin-pass-123"})
    if r.status_code != 200:
        return False, f"step 1 gave {r.status_code}"
    r = http("POST", "/api/superadmin/verify-2fa", json={"pending_token": r.json()["pending_token"], "otp": otp("+256700000099")})
    if r.status_code == 200:
        STATE["S"] = {"Authorization": "Bearer " + r.json()["token"]}
    return r.status_code == 200, r.text[:100]


@check("core", "superadmin lists schools")
def _():
    return http("GET", "/api/superadmin/schools", headers=bearer("S")).status_code == 200


@check("core", "superadmin enrolls a school")
def _():
    r = http("POST", "/api/superadmin/schools", headers=bearer("S"),
             json={"name": "Test Sch", "location": "Gulu", "level": "secondary", "offers_o_level": True,
                   "offers_a_level": True, "admin_name": "A", "admin_phone": "+256700000050"})
    return r.status_code == 200, r.text[:100]


@check("core", "forgot-password responds generically")
def _():
    need("sid")
    r = http("POST", "/api/teacher/forgot-password", json={"phone": "+256700000010", "school_id": STATE["sid"]})
    return r.status_code == 200, r.status_code


# =========================================================================== extra
@check("extra", "forgot-password gives the same body for an unknown phone (no enumeration)")
def _():
    need("sid")
    a = http("POST", "/api/teacher/forgot-password", json={"phone": "+256700000010", "school_id": STATE["sid"]})
    b = http("POST", "/api/teacher/forgot-password", json={"phone": "+256799999999", "school_id": STATE["sid"]})
    return a.status_code == b.status_code == 200 and a.json() == b.json(), f"{a.status_code} {a.text[:50]} / {b.status_code} {b.text[:50]}"


@check("extra", "no token: protected routes answer 401 or 403")
def _():
    codes = [http("GET", p).status_code for p in ("/api/admin/dashboard", "/api/parent/children", "/api/superadmin/schools")]
    return all(c in (401, 403) for c in codes), codes


@check("extra", "parent token is forbidden on admin and superadmin routes")
def _():
    codes = [http("GET", p, headers=bearer("P")).status_code for p in ("/api/admin/dashboard", "/api/superadmin/schools")]
    return all(c in (401, 403) for c in codes), codes


@check("extra", "admin token is forbidden on superadmin routes")
def _():
    r = http("GET", "/api/superadmin/schools", headers=bearer("A"))
    return r.status_code in (401, 403), r.status_code


@check("extra", "a pending 2FA token cannot be used as a session token")
def _():
    need("sid")
    r = http("POST", "/api/teacher/login", json={"phone": "+256700000020", "password": "admin-pass-123", "school_id": STATE["sid"]})
    if r.status_code != 200:
        return False, f"login gave {r.status_code}"
    r2 = http("GET", "/api/admin/dashboard", headers={"Authorization": "Bearer " + r.json()["pending_token"]})
    return r2.status_code in (401, 403), r2.status_code


@check("extra", "a bad OTP is rejected")
def _():
    need("sid")
    r = http("POST", "/api/teacher/login", json={"phone": "+256700000020", "password": "admin-pass-123", "school_id": STATE["sid"]})
    r2 = http("POST", "/api/teacher/verify-2fa", json={"pending_token": r.json()["pending_token"], "otp": "000000"})
    return r2.status_code in (400, 401), r2.status_code


@check("extra", "reset-password rejects a short password (400)")
def _():
    need("sid")
    r = http("POST", "/api/teacher/reset-password",
             json={"phone": "+256700000010", "school_id": STATE["sid"], "otp": "000000", "new_password": "short"})
    return r.status_code == 400, r.status_code


@check("extra", "first login with a temporary password forces a password change")
def _():
    """Needs the temporary password, which is only sent by SMS. Task P0-6 adds a dev-only
    `dev_temp_password` field to the create-teacher response (present only when
    ENVIRONMENT == development). SKIP until that field exists."""
    need("sid", "created_teacher_resp")
    tmp = STATE["created_teacher_resp"].get("dev_temp_password")
    if not tmp:
        raise Skip("create-teacher response has no dev_temp_password yet (P0-6)")
    phone = "+256700000030"
    r = http("POST", "/api/teacher/login", json={"phone": phone, "password": tmp, "school_id": STATE["sid"]})
    r = http("POST", "/api/teacher/verify-2fa", json={"pending_token": r.json()["pending_token"], "otp": otp(phone)})
    if not (r.status_code == 200 and r.json().get("requires_password_change")):
        return False, r.text[:100]
    r2 = http("POST", "/api/teacher/set-new-password", json={"change_token": r.json()["change_token"], "new_password": "fresh-pass-789"})
    if r2.status_code != 200:
        return False, f"set-new-password gave {r2.status_code}"
    staff_login(phone, "fresh-pass-789", STATE["sid"])
    return True


# The reset check runs LAST among extras because it changes the seeded teacher's password.
@check("extra", "reset-password with the SMS code, then login works with the new password")
def _():
    need("sid")
    phone, new_pw = "+256700000010", "new-teacher-pass-456"
    http("POST", "/api/teacher/forgot-password", json={"phone": phone, "school_id": STATE["sid"]})
    r = http("POST", "/api/teacher/reset-password",
             json={"phone": phone, "school_id": STATE["sid"], "otp": otp(phone), "new_password": new_pw})
    if r.status_code != 200:
        return False, f"reset gave {r.status_code} {r.text[:80]}"
    staff_login(phone, new_pw, STATE["sid"])
    return True


# =========================================================================== phase2 (informational)
@check("phase2", "CORS allows the Android WebView origin https://localhost")
def _():
    r = http("OPTIONS", "/api/health", headers={"Origin": "https://localhost", "Access-Control-Request-Method": "GET"})
    got = r.headers.get("access-control-allow-origin")
    return got == "https://localhost", got


@check("phase2", "CORS allows the iOS WebView origin capacitor://localhost")
def _():
    r = http("OPTIONS", "/api/health", headers={"Origin": "capacitor://localhost", "Access-Control-Request-Method": "GET"})
    got = r.headers.get("access-control-allow-origin")
    return got == "capacitor://localhost", got


@check("phase2", "minimum app version endpoint exists")
def _():
    r = http("GET", "/api/app/min-version")
    return r.status_code == 200, r.status_code


# =========================================================================== summary
def summarise():
    groups = {}
    for g, n, s, d in RESULTS:
        groups.setdefault(g, {"PASS": 0, "FAIL": 0, "SKIP": 0})[s] += 1
    print("\n" + "=" * 60)
    for g in ("core", "extra", "phase2"):
        if g in groups:
            c = groups[g]
            print(f"{g:7} {c['PASS']}/{sum(c.values())} pass, {c['FAIL']} fail, {c['SKIP']} skip")
    bad = [(g, n, s, d) for g, n, s, d in RESULTS if s != "PASS" and g != "phase2"]
    if bad:
        print("\nNeeds attention:")
        for g, n, s, d in bad:
            print(f"  {s} [{g}] {n}" + (f"  ({d})" if d else ""))
    try:
        with open(ARGS.report, "w") as f:
            json.dump({"base": BASE, "groups": groups,
                       "results": [dict(group=g, name=n, status=s, detail=d) for g, n, s, d in RESULTS]}, f, indent=2)
        print(f"\nreport written to {ARGS.report}")
    except OSError as e:
        print(f"(could not write report: {e})")
    return not any(s == "FAIL" for g, n, s, d in RESULTS if g in ("core", "extra"))


sys.exit(0 if summarise() else 1)
