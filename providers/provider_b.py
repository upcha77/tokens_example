"""Provider B — Cookie-authenticated console API (no public endpoints).

Many consumer AI subscriptions expose a *console* dashboard (browser-only)
but no public REST API. The realistic pattern, when scraping this from your
own logged-in browser session, is:

    1. Run a headless Chromium (or a normal browser with --remote-debugging-port)
    2. Log in once (QR / OAuth / email magic link)
    3. Extract session cookies via CDP `Network.getAllCookies`
    4. Hit the JSON endpoints the SPA calls, but with a Cookie header

Adjust these three things for your provider:
  1. COOKIE_FILE   (where the refresh script dumps cookies)
  2. BASE_URL      (the SPA origin, e.g. console.example-b.com)
  3. ENDPOINTS     (camelCase path list — found by inspecting Network
                    traffic in DevTools with the dashboard open)

The example endpoints below are intentionally placeholder.
"""

import json
import os
from datetime import datetime, timezone, timedelta


COOKIE_FILE = "~/.local/share/tokens_example/cookies_b.txt"
BASE_URL = "https://console.example-b.com"
ENDPOINTS = (
    "/api/v1/tokenPlan/detail",
    "/api/v1/tokenPlan/usage",
)


def _load_cookies() -> str | None:
    path = os.path.expanduser(COOKIE_FILE)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return f.read().strip()


def _get(path: str, cookies: str) -> dict:
    """Tiny GET-with-cookie helper. Returns dict with `code`/`data` shape
    or `{"code": -1, "message": "..."}` on failure.
    """
    import urllib.request
    import urllib.error

    req = urllib.request.Request(f"{BASE_URL}{path}")
    req.add_header("Cookie", cookies)
    req.add_header("Accept", "application/json")

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return {"code": e.code, "message": str(e.reason)}
    except Exception as e:
        return {"code": -1, "message": str(e)}


def _parse(detail: dict, usage: dict) -> dict:
    """Map the two JSON objects the SPA returns into a normalized dict.

    Fictional response shape (replace these JSON paths with your own):
        detail.data = {planName, planCode, currentPeriodEnd, enableAutoRenew, ...}
        usage.data = {percent, items:[{name, used, limit}, ...], monthUsage:{percent}}
    """
    dd = detail.get("data") or {}
    ud = usage.get("data") or {}

    used = total = 0
    for item in ud.get("items", []):
        if item.get("name") == "plan_total_token":
            used = item.get("used") or 0
            total = item.get("limit") or 0
            break

    plan_percent = (ud.get("percent") or 0) * 100      # 0.01 -> 1.0
    month = ud.get("monthUsage") or {}
    month_percent = (month.get("percent") or 0) * 100

    # Parse "YYYY-MM-DD HH:MM:SS" into ISO + remaining days
    end_str = dd.get("currentPeriodEnd") or ""
    end_iso = None
    remaining_days = None
    if end_str:
        try:
            end_dt = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")
            end_iso = end_dt.isoformat()
            remaining_days = max(0, (end_dt - datetime.now()).days)
        except ValueError:
            pass

    return {
        "source": "cookie",
        "plan": dd.get("planName") or "unknown",
        "plan_code": dd.get("planCode") or "",
        "auto_renew": dd.get("enableAutoRenew", False),
        "used": used,
        "total": total,
        "remaining": (total - used) if total else 0,
        "usage_percent": round(plan_percent, 2),
        "month_percent": round(month_percent, 2),
        "remaining_days": remaining_days,
        "period_end": end_iso,
        "checked_at": datetime.now(timezone(timedelta(hours=9))).isoformat(),
    }


def fetch() -> dict:
    cookies = _load_cookies()
    if not cookies:
        return {"source": "missing", "error": f"cookie file not found: {COOKIE_FILE}"}

    detail = _get(ENDPOINTS[0], cookies)
    if detail.get("code") != 0:
        return {"source": "error", "error": detail.get("message", "detail failed")}

    usage = _get(ENDPOINTS[1], cookies)
    if usage.get("code") != 0:
        return {"source": "error", "error": usage.get("message", "usage failed")}

    return _parse(detail, usage)


if __name__ == "__main__":
    print(json.dumps(fetch(), indent=2, ensure_ascii=False))
