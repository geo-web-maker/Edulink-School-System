"""Back up, list and restore.

    python -m backend.workers.backup_worker run [--source github] [--full]
    python -m backend.workers.backup_worker list --scope school-3 [--source app]
    python -m backend.workers.backup_worker restore --scope school-3 [--source app] [--at 2027-01-02T09:00]
    python -m backend.workers.backup_worker restore --deleted deleted/school-3/<time>.bin --section school

restore writes to the database in RESTORE_DATABASE_URL, which must be empty
(except --section central, which adds a deleted school's rows back).
Times are UTC.
"""
import argparse
import os
import sys
from datetime import datetime

from ..database import engine
from ..services import backups


def main() -> int:
    parser = argparse.ArgumentParser(prog="backup_worker")
    parser.add_argument("action", choices=["run", "list", "restore"])
    parser.add_argument("--source", default="app", choices=["app", "github"])
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--scope", help="central or school-<id>")
    parser.add_argument("--at")
    parser.add_argument("--deleted")
    parser.add_argument("--section", choices=["school", "central"])
    args = parser.parse_args()

    if args.action == "run":
        results = backups.run_all(engine, args.source, full=args.full)
        for result in results:
            print(result)
        return 1 if any("error" in result for result in results) else 0

    if args.action == "list":
        prefix = f"{args.source}/{args.scope}/" if args.scope else "deleted/"
        print("\n".join(backups.list_keys(prefix)) or "Nothing found")
        return 0

    url = os.getenv("RESTORE_DATABASE_URL", "")
    if not url:
        parser.error("set RESTORE_DATABASE_URL to the database to restore into")
    if args.deleted:
        if not args.section:
            parser.error("--deleted needs --section")
        data = backups._get(args.deleted)[args.section]
        total = backups.restore(url, data, args.section == "school", require_empty=args.section == "school")
    else:
        if not args.scope:
            parser.error("--scope is required")
        at = datetime.fromisoformat(args.at) if args.at else None
        data = backups.load_chain(args.source, args.scope, at)
        total = backups.restore(url, data, args.scope != "central")
    print(f"Restored {total} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
