"""Storage layer: decides WHAT goes where. The session performs the actual connector calls
(Python cannot call claude.ai connectors). State lives in job["files"] inside the tool's db."""
from .base import floor_kind, plan_put, record_put, latest, PROVIDERS  # noqa: F401
from . import stamp  # noqa: F401
