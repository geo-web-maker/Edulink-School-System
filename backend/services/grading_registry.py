"""Typed validation registry for M15 grading-profile settings."""
from __future__ import annotations

from copy import deepcopy

SETTING_LABELS = {
    "components": "Assessment components",
    "bands": "Grade bands",
    "outcome_type": "Outcome type",
    "division_rules": "Division rules",
    "subject_rules": "Subject rules",
    "pass_mark": "Pass mark",
    "rounding": "Rounding",
    "missing_mark_policy": "Missing mark policy",
    "report_fields": "Report card fields",
    "ranking_rules": "Ranking rules",
    "release_rules": "Release rules",
    "export_layouts": "Export layouts",
    "attendance_mode": "Attendance mode",
}


def _number(value, key):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be a number")
    return float(value)


def validate_setting(key: str, value):
    if key not in SETTING_LABELS:
        raise ValueError(f"Unknown grading setting: {key}")
    if key == "components":
        if not isinstance(value, list) or not value:
            raise ValueError("Components must be a non-empty list")
        names, weights = set(), 0.0
        cleaned = []
        for item in value:
            if not isinstance(item, dict) or not str(item.get("name", "")).strip():
                raise ValueError("Every component needs a name")
            name = str(item["name"]).strip()
            if name.casefold() in names:
                raise ValueError(f"Duplicate component: {name}")
            names.add(name.casefold())
            maximum = _number(item.get("max_score"), f"{name} max_score")
            weight = _number(item.get("weight_percent"), f"{name} weight_percent")
            if maximum <= 0 or weight < 0 or weight > 100:
                raise ValueError(f"{name} max score must be positive and weight between 0 and 100")
            standalone = bool(item.get("standalone", False))
            if not standalone:
                weights += weight
            cleaned.append({"name": name, "max_score": maximum, "weight_percent": weight, "standalone": standalone})
        if abs(weights - 100) > 0.01:
            raise ValueError(f"Non-standalone component weights must total 100 (currently {weights:g})")
        return cleaned
    if key == "bands":
        if not isinstance(value, list) or not value:
            raise ValueError("Grade bands must be a non-empty list")
        rows = []
        for item in value:
            if not isinstance(item, dict) or not str(item.get("label", "")).strip():
                raise ValueError("Every grade band needs a label")
            low, high = _number(item.get("min_percent"), "Band minimum"), _number(item.get("max_percent"), "Band maximum")
            if low < 0 or high > 100 or low > high:
                raise ValueError(f"Invalid range for band {item['label']}")
            rows.append({"label": str(item["label"]).strip(), "min_percent": low, "max_percent": high,
                         "points": item.get("points"), "is_principal_subject_band": bool(item.get("is_principal_subject_band", True))})
        if len({row["label"].casefold() for row in rows}) != len(rows):
            raise ValueError("Grade band labels must be unique")
        ordered = sorted(rows, key=lambda row: row["min_percent"])
        if ordered[0]["min_percent"] != 0 or ordered[-1]["max_percent"] != 100:
            raise ValueError("Grade bands must cover 0 to 100")
        for previous, current in zip(ordered, ordered[1:]):
            if current["min_percent"] <= previous["max_percent"]:
                raise ValueError(f"Bands overlap between {previous['label']} and {current['label']}")
            if round(current["min_percent"] - previous["max_percent"], 4) > 0.011:
                raise ValueError(f"Bands have a gap between {previous['label']} and {current['label']}")
        return ordered
    if key == "outcome_type":
        if value not in {"letter", "points", "division"}:
            raise ValueError("Outcome type must be letter, points or division")
        return value
    if key == "pass_mark":
        number = _number(value, "Pass mark")
        if not 0 <= number <= 100:
            raise ValueError("Pass mark must be between 0 and 100")
        return number
    if key == "rounding":
        if not isinstance(value, dict):
            raise ValueError("Rounding must be an object")
        decimals = int(value.get("decimals", 0))
        if decimals < 0 or decimals > 2 or value.get("method", "half_up") != "half_up":
            raise ValueError("Rounding supports 0-2 decimals using half_up")
        return {"decimals": decimals, "method": "half_up"}
    if key == "missing_mark_policy":
        if value not in {"excluded", "zero", "blocks_release"}:
            raise ValueError("Missing mark policy must be excluded, zero or blocks_release")
        return value
    if key == "attendance_mode":
        if value not in {"per_period", "first_teacher", "class_teacher"}:
            raise ValueError("Attendance mode must be per_period, first_teacher or class_teacher")
        return value
    # Remaining settings are structured JSON; reject scalars and cap size.
    if not isinstance(value, (dict, list)):
        raise ValueError(f"{SETTING_LABELS[key]} must be an object or list")
    import json
    if len(json.dumps(value, ensure_ascii=False)) > 100_000:
        raise ValueError(f"{SETTING_LABELS[key]} is too large")
    return deepcopy(value)


def validate_profile_changes(changes: dict) -> dict:
    if not isinstance(changes, dict) or not changes:
        raise ValueError("At least one setting must be supplied")
    return {key: validate_setting(key, value) for key, value in changes.items()}
