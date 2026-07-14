"""Provider A — Official REST API + Bearer token pattern.

Source-of-truth: standardized REST endpoint, authenticated with an API key
issued by the provider console.

Adjust these three things to plug in your real provider:
  1. ENDPOINT (env URL)
  2. ENV_VAR (where you store the API key)
  3. response schema mapping in `_parse()`

The function returns a normalized dict so the dashboard layer never has to
care which provider it came from.
"""

import os
import json
import urllib.request
import urllib.error
from datetime import datetime, timezone


ENV_VAR = "PROVIDER_A_API_KEY"   # e.g. "PROVIDER_A_API_KEY" in your .env
ENDPOINT = "https://api.example-a.com/v1/usage/remains"


def _parse(body: dict) -> dict:
    """Map provider-specific JSON to the normalized schema.

    Expected (fictional) response shape:
        {
          "base_resp": {"status_code": 0},
          "model_remains": [{
            "current_interval_total_count": 1500,
            "current_interval_usage_count": 109,   # USED, not remaining!
            "current_weekly_total_count": 15000,
            "current_weekly_usage_count": 830,
            "end_time": 1752355200000,              # ms epoch
            "weekly_end_time": 1752873600000
          }]
        }
    """
    rows = body.get("model_remains") or []
    if not rows:
        return {"error": "no rows"}

    r = rows[0]
    total_5h = r.get("current_interval_total_count") or 1500
    used_5h = r.get("current_interval_usage_count") or 0
    total_w = r.get("current_weekly_total_count") or 15000
    used_w = r.get("current_weekly_usage_count") or 0

    def ts_to_iso(ms):
        if not ms:
            return None
        return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()

    return {
        "source": "api",
        "plan": r.get("plan_name", "default"),
        "windows": {
            "5h": {
                "used": used_5h,
                "total": total_5h,
                "percent": round(used_5h / total_5h * 100, 2) if total_5h else 0,
                "reset_iso": ts_to_iso(r.get("end_time")),
            },
            "weekly": {
                "used": used_w,
                "total": total_w,
                "percent": round(used_w / total_w * 100, 2) if total_w else 0,
                "reset_iso": ts_to_iso(r.get("weekly_end_time")),
            },
        },
    }


def fetch() -> dict:
    """Fetch normalized usage for Provider A.

    Returns
    -------
    dict with one of:
        {"source": "api", "plan": ..., "windows": {...}}   # success
        {"source": "missing", "error": "..."}              # no key
        {"source": "error", "error": "..."}                # api failed
    """
    api_key = os.environ.get(ENV_VAR, "").strip()
    if not api_key:
        return {"source": "missing", "error": f"{ENV_VAR} not set"}

    req = urllib.request.Request(ENDPOINT)
    req.add_header("Authorization", f"Bearer {api_key}")
    req.add_header("Accept", "application/json")

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return {"source": "error", "error": f"http {e.code}: {e.reason}"}
    except Exception as e:
        return {"source": "error", "error": f"network: {e}"}

    if body.get("base_resp", {}).get("status_code") != 0:
        return {"source": "error", "error": "provider says no"}

    parsed = _parse(body)
    if "error" in parsed:
        return {"source": "error", **parsed}
    return parsed


if __name__ == "__main__":
    print(json.dumps(fetch(), indent=2, ensure_ascii=False))
