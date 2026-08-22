"""
Guide S7 "Template mapping engine (dynamic, self-improving)".

Flow this module implements:
  1. fingerprint_template()   -- hash a header row so the same template
                                  is recognized next time it's seen.
  2. guess_mapping()          -- fuzzy-match unfamiliar headers against
                                  known field aliases, with a confidence
                                  score per column so the UI can flag
                                  low-confidence guesses for review.
  3. carry_forward_mapping()  -- when a template is revised (new
                                  fingerprint), fuzzy-match its headers
                                  against the *previous* mapping's field
                                  names first, so a revision costs one
                                  re-confirmation, not a full rebuild.

Nothing here talks to the DB directly -- routers/uneb.py owns
TemplateMapping persistence, keeping this module pure and testable.

KNOWN GAP (guide S7 "open item"): the alias dictionary below is a
starting point, not verified against a real UNEB CA/project template.
Replace/extend FIELD_ALIASES once an actual template copy is in hand.
"""
import difflib
import hashlib
from typing import Optional

# internal_field_name -> known header spellings seen across schools/years.
# Extend this as real templates are collected -- it's the whole engine's
# cold-start knowledge before platform-wide learned mappings take over.
FIELD_ALIASES: dict[str, list[str]] = {
    "uneb_index_number": ["index no", "index number", "candidate no", "candidate number", "uneb index"],
    "student_name": ["name", "candidate name", "student name", "full name"],
    "subject_achievement_score": ["subject achievement", "sa score", "achievement score"],
    "activity_of_integration_score": ["aoi", "activity of integration", "aoi score"],
    "project_planning_score": ["project planning", "planning score"],
    "project_implementation_score": ["project implementation", "implementation score"],
    "class_name": ["class", "stream", "class/stream"],
    "gender": ["sex", "gender"],
}

CONFIDENCE_REVIEW_THRESHOLD = 0.72  # below this, the UI must flag for review (open item: confirm against real usage)
CONFIDENCE_AUTO_ACCEPT = 0.9


def fingerprint_template(headers: list[str], sheet_name: str) -> str:
    """Hash of (header row + sheet name + column count) -- guide S7's
    exact fingerprint definition, so the same uploaded file always
    resolves to the same TemplateMapping row."""
    normalized = "|".join(h.strip().lower() for h in headers)
    raw = f"{sheet_name.strip().lower()}::{len(headers)}::{normalized}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _best_alias_match(header: str) -> tuple[Optional[str], float]:
    header_norm = header.strip().lower()
    best_field, best_score = None, 0.0
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            score = difflib.SequenceMatcher(None, header_norm, alias).ratio()
            if score > best_score:
                best_field, best_score = field, score
    return best_field, round(best_score, 3)


def guess_mapping(headers: list[str]) -> dict[str, dict]:
    """{header: {"field": internal_name_or_None, "confidence": float, "needs_review": bool}}"""
    result = {}
    for header in headers:
        field, confidence = _best_alias_match(header)
        result[header] = {
            "field": field,
            "confidence": confidence,
            "needs_review": confidence < CONFIDENCE_REVIEW_THRESHOLD,
        }
    return result


def carry_forward_mapping(headers: list[str], previous_column_map: dict[str, str]) -> dict[str, dict]:
    """Guide S7: a revised template fuzzy-matches against the *previous*
    mapping's field names first (better signal than the generic alias
    dictionary), falling back to guess_mapping() per-column when a
    header doesn't resemble anything in the previous mapping."""
    prev_headers = list(previous_column_map.keys())
    result = {}
    for header in headers:
        match = difflib.get_close_matches(header, prev_headers, n=1, cutoff=0.6)
        if match:
            field = previous_column_map[match[0]]
            confidence = difflib.SequenceMatcher(None, header.lower(), match[0].lower()).ratio()
            result[header] = {
                "field": field,
                "confidence": round(confidence, 3),
                "needs_review": confidence < CONFIDENCE_REVIEW_THRESHOLD,
            }
        else:
            field, confidence = _best_alias_match(header)
            result[header] = {"field": field, "confidence": confidence, "needs_review": True}
    return result
