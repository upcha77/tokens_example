"""Minimal stdlib HTTP server for the static dashboard.

Why not `python -m http.server`?
    Because the dashboard's "Refresh" button needs to trigger a backend
    refresh, not just re-fetch the same data.json. This server exposes:

        GET  /            -> serve web/static/index.html
        GET  /<file>      -> serve web/static/<file>
        GET  /data.json   -> serve the latest cached snapshot
        POST /refresh     -> run core.refresh synchronously, then serve new

Run:
    python -m core.server --port 8765
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STATIC_DIR = ROOT / "web" / "static"
DATA_PATH = STATIC_DIR / "data.json"

KST = timezone(timedelta(hours=9))

# Defer the import — server boots faster + avoids heavy imports on first hit.
def _refresh_now() -> tuple[bool, str, float]:
    from core.refresh import run, write_out

    t0 = time.time()
    try:
        result = run()
        write_out(result, DATA_PATH)
        elapsed = time.time() - t0
        return True, result["timestamp"], elapsed
    except Exception as e:
        return False, f"refresh error: {e}", time.time() - t0


class Handler(BaseHTTPRequestHandler):
    # Quieter logs
    def log_message(self, fmt, *args):
        sys.stderr.write(
            f"[{datetime.now(KST).strftime('%H:%M:%S')}] "
            f"{self.address_string()} {fmt % args}\n"
        )

    def _send(self, status: int, body: bytes, content_type: str,
              extra_headers: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        # No-store: never let an intermediate cache show stale data.json
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0] or "/"

        if path == "/" or path == "/index.html":
            f = STATIC_DIR / "index.html"
            if not f.exists():
                self._send(404, b"index.html not built", "text/plain")
                return
            return self._send(200, f.read_bytes(), "text/html; charset=utf-8")

        if path == "/data.json":
            if not DATA_PATH.exists():
                return self._send(503, b'{"providers":{}}', "application/json")
            return self._send(
                200,
                DATA_PATH.read_bytes(),
                "application/json; charset=utf-8",
            )

        # Generic static file fallback
        f = STATIC_DIR / path.lstrip("/")
        if f.is_file():
            ct = "text/css" if f.suffix == ".css" else \
                 "application/javascript" if f.suffix == ".js" else \
                 "application/octet-stream"
            return self._send(200, f.read_bytes(), f"{ct}; charset=utf-8")

        self._send(404, f"not found: {path}".encode(), "text/plain")

    def do_POST(self):
        if self.path.rstrip("/") == "/refresh":
            ok, ts_or_err, elapsed = _refresh_now()
            payload = {
                "ok": ok,
                "elapsed_sec": round(elapsed, 2),
                "timestamp": ts_or_err,
            }
            self._send(
                200 if ok else 500,
                json.dumps(payload).encode(),
                "application/json; charset=utf-8",
            )
            return

        self._send(404, b'{"ok":false}', "application/json")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()

    print(f"serving {STATIC_DIR} on http://{args.host}:{args.port}")
    print(f"  POST /refresh -> refresh + write data.json")
    print(f"  GET  /data.json -> latest snapshot")

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
