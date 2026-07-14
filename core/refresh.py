"""Aggregate usage from all registered providers into one JSON.

Usage:
    python -m core.refresh                    # refresh + write data.json
    python -m core.refresh --print            # refresh + print to stdout
    python -m core.refresh --only provider_b  # refresh a single provider

Output file (default): ./web/static/data.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

# Same dir import (so this works both as `python -m core.refresh` and as a
# plain script). project-root is on sys.path when running as a module.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from providers import all_providers  # noqa: E402


DEFAULT_OUTPUT = ROOT / "web" / "static" / "data.json"

KST = timezone(timedelta(hours=9))


def _now_iso() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def run(only: str | None = None) -> dict:
    """Fetch from every provider (or one) and return the merged dict.

    Failures are NOT fatal: each provider is wrapped in try/except so a
    single bad call can't poison the whole dashboard.
    """
    providers = all_providers()
    if only:
        providers = {k: v for k, v in providers.items() if k == only}

    result = {
        "timestamp": _now_iso(),
        "providers": {},
    }

    for name, fn in providers.items():
        t0 = time.time()
        try:
            data = fn()
        except Exception as e:
            data = {"source": "error", "error": f"unhandled: {e}"}

        result["providers"][name] = {
            "fetched_in_ms": int((time.time() - t0) * 1000),
            **data,
        }

    return result


def write_out(result: dict, path: Path | None = None) -> Path:
    out = Path(path or DEFAULT_OUTPUT)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    return out


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--print", action="store_true",
                   help="print JSON to stdout instead of writing file")
    p.add_argument("--out", type=str, default=None,
                   help="output file path (default: web/static/data.json)")
    p.add_argument("--only", type=str, default=None,
                   help="only refresh this provider (matches display name)")
    args = p.parse_args()

    result = run(only=args.only)

    if args.print:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        out = write_out(result, Path(args.out) if args.out else None)
        # Single-line summary for cron / log files
        summary = " | ".join(
            f"{k}={v.get('source','?')}"
            for k, v in result["providers"].items()
        )
        print(f"[{result['timestamp']}] wrote {out} :: {summary}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
