"""School-admin authentication has an audience distinct from teachers."""
from .staff_auth import admin_router

router = admin_router
