"""Provider C — CLI-based stats aggregator with optional DOM scraping.

Pattern for providers that ship a local CLI (e.g. an LLM toolbelt) and no
public quota API:

    1. Run the CLI as a subprocess (`<tool> stats --models` style)
    2. Parse the text table with regex — each row per model + metrics
    3. Optionally enrich with a *separate* browser DOM scrape if you also
       want rolling/weekly/monthly percentages displayed on a web console

The CLI portion is dead simple (text → regex). The DOM portion, when you
need it, is the most fragile piece — covered at the end.

Adjust these three things:
  1. CLI command (BIN)
  2. the four regexes for model rows + 4 metric rows
  3. BROWSER_PARAMS for the optional DOM scrape
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path


BIN = "example-tool"
CLI_TIMEOUT = 30

# Output of `<BIN> stats --models` looks like:
#   ┃ example-org/example-model-3 ┃
#       Messages       1,234
#       Input Tokens   4.4M
#       Output Tokens  232.2K
#       Cost           $0.42
#
# These four regexes are designed to be tolerant of any box-drawing char.
ROW_MODEL = re.compile(r"[│|]\s*([\w\-/.]+)\s*[│|]")
ROW_MESSAGES = re.compile(r"Messages\s+([\d,]+)")
ROW_INPUT = re.compile(r"Input Tokens\s+([\d.KM]+)")
ROW_OUTPUT = re.compile(r"Output Tokens\s+([\d.KM]+)")
ROW_COST = re.compile(r"Cost\s+\$?([\d.]+)")

# Models whose id starts with this prefix are aggregated under "Provider C".
# In the real world this is something like "<org>/" — a model-id prefix
# unique to the tool's namespace (so unrelated rows are skipped).
MODEL_PREFIX = "example-org/"

# --- optional DOM scrape ---------------------------------------------------
# Only used if BROWSER_PAGE_URL is set. Set to None to skip.
BROWSER_PAGE_URL = None   # e.g. "https://console.example-c.com/usage"


def _parse_token(s: str) -> int:
    """Parse '4.4M' -> 4_400_000, '232.2K' -> 232_200."""
    s = s.strip().upper()
    if s.endswith("M"):
        return int(float(s[:-1]) * 1_000_000)
    if s.endswith("K"):
        return int(float(s[:-1]) * 1_000)
    try:
        return int(float(s))
    except ValueError:
        return 0


def _parse_cli(text: str) -> dict:
    models = []
    current = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        m = ROW_MODEL.search(line)
        if m:
            name = m.group(1).strip()
            if name.startswith(MODEL_PREFIX):
                current = {
                    "name": name,
                    "messages": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cost": 0.0,
                }
                models.append(current)
            else:
                current = None
            continue

        if current is None:
            continue

        if (m := ROW_MESSAGES.search(line)):
            current["messages"] = int(m.group(1).replace(",", ""))
        elif (m := ROW_INPUT.search(line)):
            current["input_tokens"] = _parse_token(m.group(1))
        elif (m := ROW_OUTPUT.search(line)):
            current["output_tokens"] = _parse_token(m.group(1))
        elif (m := ROW_COST.search(line)):
            current["cost"] = float(m.group(1))

    return {
        "models": models,
        "total_messages": sum(m["messages"] for m in models),
        "total_input_tokens": sum(m["input_tokens"] for m in models),
        "total_output_tokens": sum(m["output_tokens"] for m in models),
        "total_cost": round(sum(m["cost"] for m in models), 2),
        "model_count": len(models),
    }


def _scrape_browser() -> dict:
    """Optional: scrape rolling/weekly/monthly % from the SPA DOM.

    If BROWSER_PAGE_URL is None this returns {} and is ignored by the caller.
    The pattern that survives DOM reshuffles best is targeting a stable
    attribute like `data-slot` rather than relying on text position.
    """
    if not BROWSER_PAGE_URL:
        return {}

    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.common.by import By
    except ImportError:
        return {"source": "missing", "error": "selenium not installed"}

    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument(f"--user-data-dir={Path.home()}/.local/share/tokens_example/chrome-c")

    driver = webdriver.Chrome(options=opts)
    try:
        driver.get(BROWSER_PAGE_URL)
        # Wait for stable selector — supply a UI hook that doesn't change
        # with copy/layout: data-slot="usage-item" is a good convention.
        WebDriverWait(driver, 30).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, '[data-slot="usage-item"]'))
        )

        items = driver.execute_script(
            """
            return [...document.querySelectorAll('[data-slot="usage-item"]')].map(el => {
                const text = el.textContent.trim().replace(/\\s+/g, ' ');
                let label = 'unknown';
                if (/rolling/i.test(text)) label = 'rolling';
                else if (/weekly/i.test(text)) label = 'weekly';
                else if (/monthly/i.test(text)) label = 'monthly';
                const pct = (text.match(/(\\d+)%/) || [])[1];
                return [label, pct ? parseInt(pct) : null];
            });
            """
        )

        quota = dict(items)
        return {"quota": quota, "source": "dom"}
    finally:
        driver.quit()


def fetch() -> dict:
    """Fetch normalized usage for Provider C."""
    bin_path = shutil.which(BIN)
    if not bin_path:
        return {"source": "missing", "error": f"{BIN} not in PATH"}

    try:
        result = subprocess.run(
            [BIN, "stats", "--models"],
            capture_output=True,
            text=True,
            timeout=CLI_TIMEOUT,
            cwd=str(Path.home()),
        )
    except subprocess.TimeoutExpired:
        return {"source": "error", "error": f"{BIN} timeout after {CLI_TIMEOUT}s"}

    if result.returncode != 0:
        return {"source": "error", "error": (result.stderr or "")[:200]}

    cli_data = _parse_cli(result.stdout)
    browser_data = _scrape_browser()

    return {
        "source": "cli",
        "cli": cli_data,
        "browser": browser_data,
    }


if __name__ == "__main__":
    print(json.dumps(fetch(), indent=2, ensure_ascii=False))
