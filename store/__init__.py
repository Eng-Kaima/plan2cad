"""Storage layer: decides WHAT goes where. The session performs the actual connector calls
(Python cannot call claude.ai connectors). State lives in job["files"] inside the tool's db."""
from .base import floor_kind, plan_put, record_put, latest, local_hint, PROVIDERS  # noqa: F401
