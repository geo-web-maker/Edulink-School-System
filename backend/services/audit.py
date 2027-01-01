"""Append-only audit helpers shared by the EduLink modules."""
import json
from typing import Any

from ..models.modules import AuditLog, utcnow


def audit(db, school_id: int, actor: dict | str, action: str, target: str, detail: Any = None,
          category: str = "other", client_ip: str | None = None) -> AuditLog:
    if isinstance(actor, dict):
        actor_id = str(actor.get("sub", ""))
        actor_name = str(actor.get("teacher_name") or actor.get("name") or actor.get("username") or actor_id)
    else:
        actor_id = str(actor)
        actor_name = actor_id
    row = AuditLog(
        school_id=school_id, at=utcnow(), actor_id=actor_id, actor_name=actor_name,
        action=action, category=category, target=target,
        detail_json=json.dumps(detail if detail is not None else {}, ensure_ascii=False, default=str),
        client_ip=client_ip,
    )
    db.add(row)
    db.info["school_id"] = school_id  # the log lives with the school
    db.flush()
    return row
