"""Provider modules.

Each module exports `fetch() -> dict` returning a normalized result:

    success:
        {"source": "api" | "cookie" | "cli",  ...}
    no auth:
        {"source": "missing", "error": "..."}
    failed:
        {"source": "error", "error": "..."}

The core layer (core/refresh.py) iterates a registry of these modules and
fans out the calls.
"""

from .provider_a import fetch as fetch_a
from .provider_b import fetch as fetch_b
from .provider_c import fetch as fetch_c


def all_providers() -> dict[str, callable]:
    """Return {display_name: callable} for the dashboard layer."""
    return {
        # display name : fetch() function
        "Provider A (REST)": fetch_a,
        "Provider B (Cookie)": fetch_b,
        "Provider C (CLI)": fetch_c,
    }
