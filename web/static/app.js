/* Vanilla JS dashboard — no build step, no framework.
 *
 * Renders one card per provider from /data.json.
 * The single Refresh button hits POST /refresh which runs core.refresh
 * (which iterates providers and re-writes data.json) and then we reload.
 */

const grid = document.getElementById("grid");
const mUpdated = document.getElementById("m-updated");
const mRefreshed = document.getElementById("m-refreshed");
const btn = document.getElementById("btn-refresh");

let lastFetchAt = null;

function formatTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString();
}

function pctClass(p) {
  if (p == null) return "";
  if (p >= 80) return "bad";
  if (p >= 50) return "warn";
  return "";
}

function renderCard(name, data) {
  const src = data.source || "error";
  const card = document.createElement("div");
  card.className = "card";
  card.dataset.source = src;

  const head = `
    <div class="card-head">
      <span class="card-name">${name}</span>
      <span class="card-src">${src}</span>
    </div>
  `;

  if (src === "error" || src === "missing") {
    card.innerHTML = head +
      `<div class="row"><span class="lbl">Status</span>` +
      `<span class="v error">${(data.error || src).toString()}</span></div>`;
    return card;
  }

  // Provider A style: nested windows.{5h, weekly}
  // Provider B style: flat used/total + month_percent
  // Provider C style: cli.{...} + optionally browser.{quota}
  let body = "";

  if (data.windows) {
    for (const [label, w] of Object.entries(data.windows)) {
      body += `
        <div>
          <div class="row"><span>${label}</span><span class="v">${w.used}/${w.total} · ${w.percent}%</span></div>
          <div class="bar ${pctClass(w.percent)}"><span style="width:${Math.min(w.percent || 0, 100)}%"></span></div>
          ${w.reset_iso ? `<div class="row"><span class="lbl">reset</span><span class="v muted">${formatTime(w.reset_iso)}</span></div>` : ""}
        </div>
      `;
    }
  }

  if (typeof data.used === "number" && typeof data.total === "number") {
    const pct = data.usage_percent ?? (data.total ? (data.used / data.total) * 100 : 0);
    body += `
      <div>
        <div class="row"><span>plan</span><span class="v">${data.plan || "—"}</span></div>
        <div class="row"><span>used</span><span class="v">${data.used.toLocaleString()} / ${data.total.toLocaleString()} (${pct.toFixed(1)}%)</span></div>
        <div class="bar ${pctClass(pct)}"><span style="width:${Math.min(pct, 100)}%"></span></div>
        ${data.month_percent != null ? `<div class="row"><span class="lbl">month</span><span class="v">${data.month_percent.toFixed(1)}%</span></div>` : ""}
        ${data.remaining_days != null ? `<div class="row"><span class="lbl">days left</span><span class="v muted">${data.remaining_days}</span></div>` : ""}
        ${data.auto_renew != null ? `<div class="row"><span class="lbl">auto-renew</span><span class="v">${data.auto_renew ? "on" : "off"}</span></div>` : ""}
      </div>
    `;
  }

  if (data.cli) {
    const c = data.cli;
    body += `
      <div>
        <div class="row"><span>models</span><span class="v">${c.model_count || 0}</span></div>
        <div class="row"><span>messages</span><span class="v">${(c.total_messages || 0).toLocaleString()}</span></div>
        <div class="row"><span>tokens in/out</span><span class="v">${(c.total_input_tokens || 0).toLocaleString()} / ${(c.total_output_tokens || 0).toLocaleString()}</span></div>
        <div class="row"><span>cost</span><span class="v">$${(c.total_cost || 0).toFixed(2)}</span></div>
      </div>
    `;
  }

  if (data.browser && data.browser.quota) {
    const q = data.browser.quota;
    for (const [label, pct] of Object.entries(q)) {
      body += `
        <div>
          <div class="row"><span>${label}</span><span class="v">${pct == null ? "—" : pct + "%"}</span></div>
          <div class="bar ${pctClass(pct)}"><span style="width:${Math.min(pct || 0, 100)}%"></span></div>
        </div>
      `;
    }
  }

  card.innerHTML = head + body;
  return card;
}

async function load() {
  try {
    const res = await fetch("/data.json?ts=" + Date.now(), { cache: "no-store" });
    if (!res.ok) throw new Error("data.json: " + res.status);
    const payload = await res.json();
    mUpdated.textContent = formatTime(payload.timestamp);
    mRefreshed.textContent = formatTime(lastFetchAt = new Date().toISOString());
    grid.innerHTML = "";

    const providers = payload.providers || {};
    const names = Object.keys(providers);
    if (!names.length) {
      grid.innerHTML = `<p class="hint">No providers yet. Run <code>python -m core.refresh</code> once to seed <code>data.json</code>.</p>`;
      return;
    }
    for (const name of names) {
      grid.appendChild(renderCard(name, providers[name]));
    }
  } catch (e) {
    grid.innerHTML = `<p class="hint">Could not load data.json: ${e}</p>`;
  }
}

async function refresh() {
  btn.disabled = true;
  btn.textContent = "↻ refreshing…";
  try {
    const res = await fetch("/refresh", { method: "POST" });
    const body = await res.json().catch(() => ({}));
    if (!res.ok || !body.ok) {
      alert("Refresh failed: " + (body.timestamp || res.status));
      return;
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "↻ Refresh";
  }
  await load();
}

btn.addEventListener("click", refresh);
load();
// Auto-poll every 5 minutes (matches the original dashboard's UX)
setInterval(load, 5 * 60 * 1000);
