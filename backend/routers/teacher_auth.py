"""Public import compatibility for teacher and one-release legacy auth paths."""
from .staff_auth import legacy_router as legacy_router, teacher_router  # explicit re-export (used by main.py)

router = teacher_router
