# tokens_example

🌐 **[English](README.md)** · **[한국어](README.ko.md)**

A self-contained, self-hosted **AI token-usage dashboard** that you can
clone, point at your own provider credentials, and run with a single
`python -m core.server` command.

The goal is to demonstrate the three different patterns real LLM
subscriptions fall into, **without leaking the architecture of any specific
commercial product**:

| Provider pattern | Auth | Where the data comes from |
|---|---|---|
| **A** — Public REST API | Bearer token | `GET /v1/usage/remains` |
| **B** — Cookie-auth console | Browser session | 2× `GET /api/v1/...` |
| **C** — Local CLI + optional DOM scrape | Nothing (CLI runs as your user) | `<tool> stats --models` |

The real-world equivalents are intentionally **not named** in the source.
Swap the placeholder URLs and the parser for whichever provider you want
to monitor.

---

## Layout

```
tokens_example/
├── providers/                # one module per provider pattern
│   ├── provider_a.py         # Bearer-token REST
│   ├── provider_b.py         # Cookie-auth console API
│   ├── provider_c.py         # CLI subprocess + optional Selenium DOM scrape
│   └── __init__.py
├── core/                     # orchestration + tiny stdlib HTTP server
│   ├── refresh.py            # `python -m core.refresh` -> web/static/data.json
│   └── server.py             # `python -m core.server --port 8765`
├── web/static/
│   ├── index.html
│   ├── style.css
│   ├── app.js
│   └── data.json             # written by refresh.py, ignored by git
├── .env.example
├── requirements.txt
├── pyproject.toml
├── LICENSE
└── README.md
```

---

## Quick start

```bash
git clone https://github.com/upcha77/tokens_example
cd tokens_example

python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# edit .env: paste PROVIDER_A_API_KEY, set PROVIDER_B cookie path, etc.

# 1) seed the data file (writes web/static/data.json)
python -m core.refresh

# 2) serve locally
python -m core.server --port 8765

# 3) open http://127.0.0.1:8765 and hit the Refresh button
```

That's the whole flow. There is no database, no auth, no build step.

---

## How the three provider patterns differ

### A — REST + Bearer (cleanest)

```python
req = urllib.request.Request(ENDPOINT)
req.add_header("Authorization", f"Bearer {api_key}")
```

The provider publishes a JSON REST endpoint. The only gotcha is mapping
provider field names to our normalized schema. (See the comment block at
the top of `provider_a.py`.)

### B — Cookie-auth console (no public API)

Many consumer AI subscriptions expose a dashboard but ship no public
quota API. The standard pattern:

1. Run Chromium with `--remote-debugging-port=9222` and log in once.
2. Extract the cookies via DevTools Protocol (`Network.getAllCookies`).
3. Save them to a text file.
4. Hit the SPA's JSON endpoints manually with `Cookie:` header.

Pitfalls covered in the source:
- Wrong path casing (e.g. `token-plan` vs `tokenPlan` — always inspect
  real network traffic from DevTools).
- API keys are *not* valid for console endpoints; you need the actual
  session cookies.

### C — CLI stats (no API, no DOM — just a binary on your machine)

If the tool you use has a built-in `stats` subcommand (most LLM toolbelts
have something equivalent), the simplest pattern is: **run it as a
subprocess, regex-parse the box-drawing table, aggregate per-model
rows**.

Two ways to enrich it when you also want time-windowed percentages:

1. **CLI only** — cheap, no auth, no browser session required. Shows
   per-model token counts and dollar cost.
2. **CLI + Selenium DOM scrape** — adds rolling/weekly/monthly %
   panels, but requires you to keep a logged-in browser session alive.
   The code for this is in `_scrape_browser()` and is disabled by
   default — set `BROWSER_PAGE_URL` to enable.

---

## Refresh flow

```
[ Cron / button ]
        │
        ▼
  core.server POST /refresh
        │
        ▼
  core.refresh.run() ──► providers.all_providers()  (dict[str, callable])
        │                       │
        │            ┌──────────┼─────────────┐
        ▼            ▼          ▼             ▼
   provider_a    provider_b   provider_c   (your own)
        │            │          │
        ▼            ▼          ▼
   data dict     data dict   data dict
        │            │          │
        └────────────┼──────────┘
                     ▼
       web/static/data.json   ◄── GET polled by app.js (5-min interval)
                     ▼
                 dashboard cards
```

Each provider call is wrapped in `try/except` — a single broken provider
can never poison the dashboard. The dashboard UI shows a disabled card
with `.card[data-source="error|missing"]` and the error message.

---

## Adding a 4th provider

1. Drop `providers/provider_d.py` next to the others.
2. Implement `def fetch() -> dict: ...` returning the normalized schema.
3. Register it in `providers/__init__.py:all_providers()`.
4. Refresh the dashboard.

The frontend `app.js:renderCard()` decides what to render based on which
top-level keys the result has:

- `windows`     → A-style nested windows (5h, weekly, ...)
- `used/total`  → B-style flat counters
- `cli/models`  → C-style aggregated CLI stats
- `browser.quota` → optional C-style DOM panels

A new provider can return any mix of these and the dashboard will render
whatever it finds.

---

## Permissions / safety notes

- `provider_b` reads a cookie file. **Cookie files are session secrets.**
  Treat the file with the same care as a private SSH key: `chmod 600`.
- `provider_c` runs an arbitrary CLI with `cwd=$HOME`. Don't point the
  `BIN` constant at anything you don't trust.
- The provided stdlib `core.server.py` binds to `127.0.0.1` by default.
  Put it behind a reverse proxy (Traefik / Caddy / nginx) if you
  expose it externally — the dashboard itself has no auth.

---

## License

MIT. See `LICENSE`.
