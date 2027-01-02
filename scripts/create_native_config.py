#!/usr/bin/env python3
"""Write the immutable school/app identity into Android APK assets, not web assets."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def valid_app_id(value: str) -> bool:
    return bool(re.fullmatch(r"[a-z][a-z0-9]*(?:\.[a-z][a-z0-9]*)+", value))


def create_config(context: dict) -> dict:
    school_slug = re.sub(r"[^a-z0-9]+", "", str(context.get("school_slug") or "school").lower()) or "school"
    if not school_slug[0].isalpha():
        school_slug = f"s{school_slug}"
    app = str(context.get("app") or "parent")
    app_id = str(context.get("app_id") or f"ug.edulink.{school_slug}.{app}")
    if app not in {"parent", "teacher", "admin"}:
        raise ValueError("Only parent, teacher and admin have Android apps")
    if not valid_app_id(app_id):
        raise ValueError("Invalid Android application id supplied by the build service")
    api_base = str(context.get("api_base_url") or "")
    if not api_base.startswith("https://"):
        raise ValueError("Native API URL must use HTTPS")
    branding = context.get("branding") or {}
    return {
        "schemaVersion": 1,
        "schoolId": int(context["school_id"]),
        "schoolSlug": school_slug,
        "schoolName": str(context.get("school_name") or "EduLink School"),
        "app": app,
        "appId": app_id,
        "appName": str(context.get("app_name") or f"EduLink {app.title()}"),
        "apiBaseUrl": api_base.rstrip("/"),
        "primaryColor": str(branding.get("primary_color") or "#1d4ed8"),
        "secondaryColor": str(branding.get("secondary_color") or "#0f766e"),
        "nativeCode": int(context.get("version_code") or 1),
        "webBundleVersion": str(context.get("version") or "0.0.0"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--context", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    context = json.loads(args.context.read_text(encoding="utf-8"))
    config = create_config(context)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(config, separators=(",", ":")), encoding="utf-8")
    args.output.chmod(0o600)


if __name__ == "__main__":
    main()
