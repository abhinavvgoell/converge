import { generation, monitorDraft } from "./drafts.js";
import { describe, review, starterTabs, ideaList } from "./ideas.js";
import { services, modelPage } from "./connections.js";
import { part, metal } from "./parts.js";
const $ = (s) => document.querySelector(s);
const app = $("#app");
const esc = (value) =>
  String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
const raw = (x) => `<pre>${esc(JSON.stringify(x, null, 2))}</pre>`;
const label = (s) =>
  (s || "").replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const active = (r) => ["queued", "running", "verifying"].includes(r.status);
const status = (r) =>
  `<span class="status ${esc(r.status)}">${esc(label(r.status))}</span>`;
const templates = {
  todo: ["Todo", "Count unfinished tasks and search by title."],
  expense: ["Expense Tracker", "Total the amounts and search by category."],
  inventory: [
    "Inventory Tracker",
    "Count low-stock products and search by name.",
  ],
};
const modes = { parallel: "Parallel workers", single: "Single worker" };
const providers = {
  ...services,
  fixture: "Offline fixture",
  live: "Chat Completions",
  messages: "Messages",
  auto: "Automatic routing",
};
const roles = {
  contract: "Contract",
  backend: "Backend",
  frontend: "Frontend",
  integration: "Integration",
  checks: "Verification",
};
let page = 0,
  timer,
  projects = [],
  ideas = [],
  runs = [],
  models = [];
function error(e) {
  $("#error").hidden = !e;
  $("#error").textContent = e?.message || "";
}
async function api(path, body) {
  let res, value;
  try {
    const headers = {};
    const token = sessionStorage.getItem("convergeSession");
    if (token) headers["X-Converge-Session"] = token;
    if (body !== undefined) headers["Content-Type"] = "application/json";
    res = await fetch(path, {
      headers, method: body === undefined ? "GET" : "POST",
      body: JSON.stringify(body),
    });
    value = await res.json();
  } catch {
    $("#connection").textContent = "Cloud API · Unavailable";
    throw Error("Could not reach the cloud API. Check the server and try again.");
  }
  $("#connection").textContent = "Cloud API · Connected";
  if (!res.ok)
    throw Error(
      Array.isArray(value.detail)
        ? value.detail.map((x) => x.msg).join(", ")
        : value.detail || res.statusText,
    );
  return value;
}
async function submit(button, fn) {
  if (button.disabled) return;
  const current = page;
  error(null);
  button.disabled = true;
  try {
    const next = await fn();
    if (current === page && next) {
      location.hash = next;
      return;
    }
  } catch (e) {
    if (current === page) error(e);
  }
  button.disabled = false;
}
function runRows(items) {
  return (
    items
      .map(
        (r) =>
          `<a class="line" href="#run/${r.id}"><div><strong>${esc(r.spec.title)}</strong><small>${r.created_at} UTC · ${r.id.slice(0, 8)}</small></div>${status(r)}</a>`,
      )
      .join("") || "<p>No runs yet.</p>"
  );
}
function runCount(projectId) {
  const count = runs.filter((r) => r.project_id === projectId).length;
  return count === 1 ? "1 run" : count + " runs";
}
function home() {
  const current = runs.find(active);
  const featured = current || runs[0];
  app.innerHTML = `<div class="bar"><h1>Command center</h1><a class="secondary" href="#new">Describe an idea →</a></div>
  <div class="hero"><div>${
    featured
      ? `<small class="status ${featured.status}">${label(featured.status)}</small><h2>${esc(featured.spec.title)}</h2><p>${esc(featured.spec.goal)}</p><a class="primary" href="#run/${featured.id}">${current ? "Monitor build" : "Inspect latest run"} →</a>`
      : '<h2>Start with a brief</h2><p>Plan an original web app or run a verified build from a starter.</p><a class="primary" href="#new/starter">Choose a starter →</a>'
  }</div>${part("integration")}</div>
  <div class="layout"><section class="panel">${ideas.length ? `<h2>Idea plans</h2><div class="ledger">${ideaList(ideas,esc)}</div>` : ""}<h2>Starter projects</h2><div class="ledger">${projects.map((p) => `<a class="line" href="#project/${p.id}"><div><strong>${esc(p.spec.title)}</strong><small>${esc(templates[p.spec.template]?.[0] || "Original starter")} · ${runCount(p.id)}</small></div>View plan →</a>`).join("") || "<p>Saved plans will appear here.</p>"}</div></section>
  <aside class="aside"><h2>Recent runs</h2>${runRows(runs.slice(0, 4))}</aside></div>`;
}
function create(starter) {
  app.innerHTML = `<div class="bar"><h1>New project</h1>${starterTabs}</div><div class="layout"><section class="panel"><form>
  <label>Starter<select name="template">${Object.entries(templates)
    .map(([k, v]) => `<option value="${k}">${v[0]}</option>`)
    .join("")}</select></label>
  <label>Project title<input name="title" maxlength="80" required></label>
  <label>Goal<textarea name="goal" maxlength="2000" required></textarea></label>
  <small>The goal is recorded with the project. The starter defines the supported features.</small><br>
  <button class="primary">Save and review plan →</button></form></section>
  <aside class="aside"><h2>Work assignment</h2><p id="scope"></p><h3>Included in the starter</h3><p>FastAPI, SQLite, a browser interface and create, read, update and delete operations.</p><h3>Verification</h3><p>Docker checks the API, database persistence and browser interactions before export.</p></aside></div>`;
  const f = $("form");
  if (Object.hasOwn(templates, starter)) f.template.value = starter;
  let previous;
  f.template.onchange = () => {
    const next = templates[f.template.value];
    for (const [i, key] of ["title", "goal"].entries()) {
      const field = f.elements[key];
      if (!field.value || field.value === previous?.[i]) field.value = next[i];
    }
    previous = next;
    $("#scope").textContent = next[1];
  };
  f.template.onchange();
  f.onsubmit = (e) => {
    e.preventDefault();
    submit(f.querySelector("button"), async () => {
      const p = await api("/projects", Object.fromEntries(new FormData(f)));
      return "project/" + p.id;
    });
  };
}
const options = (items) =>
  Object.entries(items)
    .map(([k, v]) => `<option value="${k}">${esc(v)}</option>`)
    .join("");
function settings() {
  const available = { fixture: providers.fixture };
  for (const m of models.filter((m) => m.configured))
    available[m.provider] = providers[m.provider] + " · " + m.model;
  if (models.some((m) => m.configured && (!m.session || m.auto))) available.auto = providers.auto;
  return `<form id="config"><h2>Build settings</h2>
  <label>Execution<select name="mode">${options(modes)}</select></label>
  <label>Provider<select name="provider">${options(available)}</select></label>
  <p id="warning">Deterministic edits. No model connection or API key required.</p>
  <details><summary>Limits and context</summary><div class="fields">
  <label>Turns<input type="number" name="max_turns" min="1" max="12" value="6" required></label>
  <label>Calls<input type="number" name="max_calls" min="1" max="48" value="18" required></label>
  <label>Repairs<input type="number" name="max_repairs" min="0" max="4" value="4" required></label>
  <label>Context<select name="context_mode">${options({ standard: "Standard", full: "Full", retrieval: "Retrieval" })}</select></label></div>
  <label id="retrieval">Retrieval bytes<input name="retrieval_budget" type="number" min="64" max="4096" value="768" required></label></details>
  <div id="cost" hidden><label>Reservation limit (µUSD)<input name="max_cost_microusd" type="number" min="0" max="10000000000" placeholder="Optional"></label><small>Estimates only. Actual charges may differ.</small></div>
  <div id="busy" role="status"></div><button class="primary">Start build →</button></form><div class="ledger"><h3>Previous runs</h3><div id="previous"></div></div>`;
}
function refreshPlanHistory(id) {
  const busy = runs.find(active);
  $("#previous").innerHTML = runRows(runs.filter((r) => r.project_id === id));
  $("#busy").innerHTML = busy
    ? `<p>One build is already running. <a href="#run/${busy.id}">Monitor ${esc(busy.spec.title)} →</a></p>`
    : "";
  $("#config button").disabled = Boolean(busy);
}
function project(p, plan) {
  app.innerHTML = `<div class="bar"><div><h1>${esc(p.spec.title)}</h1><p>${esc(p.spec.goal)}</p></div><a href="#home">All projects</a></div>
  <div class="layout"><section class="panel"><h2>Build plan</h2><div id="plan"></div><details><summary>Shared contract · ${esc(plan.revision.slice(0, 10))}</summary>${raw(plan.plan.contract)}</details></section><aside class="aside">${settings()}</aside></div>`;
  const f = $("#config");
  refreshPlanHistory(p.id);
  f.context_mode.onchange = () => {
    $("#retrieval").hidden = f.context_mode.value !== "retrieval";
    f.retrieval_budget.disabled = $("#retrieval").hidden;
  };
  f.context_mode.onchange();
  f.mode.onchange = () => {
    const single = f.mode.value === "single";
    f.max_turns.min = single && p.spec.template ? "2" : "1";
    $("#plan").innerHTML = single
      ? "<p>One worker handles both assignments in sequence. Verification follows without a worktree merge.</p>" +
        plan.plan.tasks
          .filter((x) => x.path)
          .map((x) => `<p>${esc(x.instruction)}</p>`)
          .join("")
      : plan.plan.tasks
          .map(
            (x) =>
              `<div class="line"><div><h3>${roles[x.id]}</h3>${esc(x.instruction)}</div><code>${esc(x.path)}</code></div>`,
          )
          .join("");
  };
  f.mode.onchange();
  if (p.spec.template) f.max_calls.min = "2";
  f.provider.onchange = () => {
    $("#cost").hidden = f.provider.value !== "auto";
    f.max_cost_microusd.disabled = $("#cost").hidden;
    $("#warning").textContent =
      f.provider.value === "fixture"
        ? "Deterministic edits. No model connection required."
        : "Configured endpoints may receive source and tool history. Model charges may apply.";
  };
  f.provider.onchange();
  f.addEventListener(
    "invalid",
    (e) => {
      const section = e.target.closest("details");
      if (section) section.open = true;
    },
    true,
  );
  f.onsubmit = (e) => {
    e.preventDefault();
    submit(f.querySelector("button"), async () => {
      const config = Object.fromEntries(new FormData(f));
      if (config.provider !== "auto" || !config.max_cost_microusd)
        delete config.max_cost_microusd;
      for (const k in config)
        if (k.startsWith("max_") || k === "retrieval_budget")
          config[k] = Number(config[k]);
      const r = await api("/projects/" + p.id + "/runs", config);
      return "run/" + r.id;
    });
  };
}
function evidence(rows) {
  return (
    rows
      .slice()
      .reverse()
      .map(
        ({ sequence, status, created_at, data: d }) =>
          `<details data-seq="${sequence}"><summary><small>${created_at.slice(11)} UTC</small>${esc([roles[d.task || d.owner], label(d.type || status), d.path || d.tool || d.error || d.reason].filter(Boolean).join(" · "))}</summary>${raw(d)}</details>`,
      )
      .join("") || "<p>No events recorded yet.</p>"
  );
}
function graph(run, events, selected) {
  const single = run.config.mode === "single";
  const recent = events.slice(
    Math.max(
      0,
      events.findLastIndex((e) => e.data.type === "resume"),
    ),
  );
  const states = {};
  const live = active(run);
  function state(key) {
    const waiting = live ? "Waiting" : "Skipped";
    const stopped = run.status === "failed" ? "Failed" : label(run.status);
    const verifying = recent.some((e) => e.status === "verifying");
    if (key === "checks")
      return run.status === "succeeded" ? "Complete"
        : run.status === "verifying" ? "Checking"
        : verifying ? stopped : waiting;
    if (recent.some((e) => e.data.type === "restored" &&
        (e.data.node === "integration" || e.data.node === key))) return "Restored";
    if (key === "single")
      return run.status === "running"
        ? "Working"
        : verifying
          ? "Complete"
          : recent.some((e) => e.status === "running") ? stopped : waiting;
    const last = recent
      .filter((e) => e.data.task === key || e.data.owner === key)
      .at(-1)?.data;
    if (last?.type === "finished" || last?.type === "repair_applied")
      return "Complete";
    if (!last) return waiting;
    return live ? (last.owner ? "Repairing" : "Working") : stopped;
  }
  function node(key) {
    const name = key === "single" ? "Worker" : roles[key];
    const value = (states[key] = state(key));
    const busy = ["Checking", "Working", "Repairing"].includes(value);
    return `<button data-role="${key}" aria-pressed="${selected === key}" class="node ${busy ? "hot" : ""}">${part(key === "single" ? "backend" : key)}<strong>${name}</strong><small>${value}</small></button>`;
  }
  if (single)
    return `<div class="line">${node("single")}<span>→</span>${node("checks")}</div>`;
  const nodes =
    node("contract") +
    '<div class="workers">' +
    node("backend") +
    node("frontend") +
    "</div>" +
    node("integration") +
    node("checks");
  const wire = (key, path) =>
    `<path class="${["Working", "Repairing", "Checking"].includes(states[key]) ? "moving" : states[key] === "Complete" ? "done" : ""}" d="${path}"/>`;
  return `<div class="map"><svg class="paths" viewBox="0 0 800 340" preserveAspectRatio="none" aria-hidden="true">
  ${wire("backend", "M100 170C210 170 190 90 300 90S390 170 500 170")}
  ${wire("frontend", "M100 170C210 170 190 250 300 250S390 170 500 170")}
  ${wire("checks", "M500 170H700")}</svg>${nodes}</div>`;
}
function monitor(id, current) {
  let run,
    usage,
    files,
    events = [],
    tab = "Activity",
    selected = "",
    fileToken = 0;
  const path = "/runs/" + id;
  function detail() {
    const match = events.filter((e) =>
      selected === "checks"
        ? e.status === "verifying"
        : selected === "single"
          ? e.status === "running" || Boolean(e.data.owner)
          : e.data.task === selected || e.data.owner === selected || e.data.node === selected,
    );
    const task = events
      .findLast((e) => e.data.type === "plan")
      ?.data.plan.tasks.find((x) => x.id === selected);
    const dispatch = match.findLast((e) => e.data.type === "dispatch")?.data;
    const model = dispatch?.provider
      ? providers[dispatch.provider] + " · " + dispatch.model
      : match.findLast((e) => e.data.type === "model")?.data.model;
    const brief = {
      checks: "Independent checks run inside Docker.",
      single: "One worker edits both files sequentially.",
    };
    $("#detail").innerHTML = selected
      ? `<h2>${roles[selected] || "Worker"}</h2><p>${esc(task?.instruction || brief[selected])}</p>
    ${task?.path ? `<code>${esc(task.path)}</code>` : ""}
    ${model && selected !== "checks" ? `<p>${esc(model)}</p>` : ""}
    ${evidence(match.slice(-4))}<br><button id="overview">← Run overview</button>`
      : `<h2>Run overview</h2><p>${esc(run.spec.goal)}</p>
    <div class="line">Calls <b>${usage.dispatched} / ${usage.max_calls}</b></div>
    <div class="line">Repairs <b>${usage.repairs}</b></div>
    <div class="line">Events <b>${events.length}</b></div>
    <p>Choose a stage to inspect its work.</p>`;
    if ($("#overview")) $("#overview").onclick = () => choose("");
  }
  function choose(key) {
    selected = key;
    document
      .querySelectorAll(".node")
      .forEach((n) => n.setAttribute("aria-pressed", n.dataset.role === key));
    detail();
  }
  function panel() {
    const data = $("#data");
    fileToken++;
    document
      .querySelectorAll("[data-tab]")
      .forEach((b) => b.setAttribute("aria-pressed", b.dataset.tab === tab));
    if (tab === "Activity") data.innerHTML = evidence(events);
    if (tab === "Checks") {
      const checks = Object.entries(run.latest.checks || {});
      data.innerHTML =
        checks
          .map(
            ([k, v]) =>
              `<div class="line">${esc(k === "crud" ? "CRUD" : label(k))}<b>${esc(v)}</b></div>`,
          )
          .join("") +
        evidence(
          events.filter(
            (e) => e.status === "verifying" || e.status === "failed",
          ),
        );
    }
    if (tab === "Usage") {
      const rows = {
        "Dispatched calls": usage.dispatched,
        Responses: usage.responses,
        "Repair attempts": usage.repairs,
        "Estimated tokens": usage.estimated_tokens,
        "Reported input tokens": usage.reported.prompt_tokens,
        "Reported output tokens": usage.reported.completion_tokens,
        "Reserved µUSD": usage.reserved_microusd,
        "Billed USD": usage.billed_usd,
      };
      data.innerHTML =
        Object.entries(rows)
          .map(
            ([k, v]) =>
              `<div class="line">${k}<strong>${v ?? "Unreported"}</strong></div>`,
          )
          .join("") +
        "<p>Reported counts include only responses with usage data. Reservations are estimates.</p>";
    }
    if (tab === "Settings") data.innerHTML = raw(run.config);
    if (tab === "Source") {
      if (!files) {
        data.innerHTML =
            active(run) || run.status === "interrupted"
              ? "<p>Source becomes available after verification succeeds.</p>"
              : "<p>This run ended without a verified export.</p>";
        return;
      }
      data.innerHTML = `<div class="actions">${files.map((f, i) => `<button data-file="${i}">${esc(f.name)}</button>`).join("")}</div><p id="filename"></p><pre class="source"></pre>`;
      const show = async (i) => {
        const token = ++fileToken,
          f = files[i];
        $("#filename").textContent = f.name + " · " + f.bytes + " bytes";
        $(".source").textContent = "Loading…";
        try {
          const result = await api(
            path + "/artifacts/files/" + encodeURIComponent(f.name),
          );
          if (page === current && token === fileToken)
            $(".source").textContent = result.content;
        } catch (e) {
          if (page === current && token === fileToken) error(e);
        }
      };
      data
        .querySelectorAll("button")
        .forEach((b) => (b.onclick = () => show(b.dataset.file)));
      show(0);
    }
  }
  function paint() {
    const opened = Array.from(
      app.querySelectorAll("details[open]"),
      (d) => d.dataset.seq,
    );
    const focus = document.activeElement;
    const key = focus.dataset.role || focus.dataset.tab;
    const action = active(run)
      ? '<button id="cancel" class="secondary">Cancel run</button>'
      : run.status === "interrupted"
        ? '<button id="resume" class="primary">Resume run →</button>'
        : files
          ? `<a class="primary" href="${path}/artifacts/source.zip">Download ZIP ↓</a>`
          : "";
    app.innerHTML = `<div class="bar"><div><h1>${esc(run.spec.title)}</h1><p>${esc(modes[run.config.mode])} · ${esc(providers[run.config.provider])} · <code>${id.slice(0, 8)}</code></p></div>
    <div class="actions">${status(run)}<a href="#project/${run.project_id}">View plan</a>${action}</div></div>
    ${run.latest.error || run.latest.reason ? `<div class="notice">${esc(run.latest.error || label(run.latest.reason))}</div>` : ""}
    <div class="layout">${graph(run, events, selected)}<aside class="aside" id="detail"></aside></div>
    <div class="tabs">${["Activity", "Checks", "Source", "Usage", "Settings"].map((s) => `<button data-tab="${s}">${s}</button>`).join("")}</div><section id="data"></section>`;
    app
      .querySelectorAll("[data-role]")
      .forEach((b) => (b.onclick = () => choose(b.dataset.role)));
    app.querySelectorAll("[data-tab]").forEach(
      (b) =>
        (b.onclick = () => {
          tab = b.dataset.tab;
          panel();
        }),
    );
    for (const op of ["cancel", "resume"]) {
      const b = $("#" + op);
      if (b)
        b.onclick = () =>
          submit(b, async () => {
            await api(path + "/" + op, {});
            if (current === page) route();
          });
    }
    detail();
    panel();
    for (const seq of opened)
      app
        .querySelectorAll(`[data-seq="${seq}"]`)
        .forEach((d) => (d.open = true));
    if (key)
      Array.from(app.querySelectorAll("button"))
        .find((b) => [b.dataset.role, b.dataset.tab].includes(key))
        ?.focus({ preventScroll: true });
  }
  async function poll() {
    try {
      const next = await api(path);
      const [rows, counts] = await Promise.all([
        api(path + "/events?after=" + (events.at(-1)?.sequence || 0)),
        api(path + "/usage"),
      ]);
      if (next.status === "succeeded") files = await api(path + "/artifacts");
      if (current !== page) return;
      const changed = rows.length || run?.status !== next.status;
      run = next;
      usage = counts;
      events.push(...rows);
      error(null);
      if (changed) paint();
      if (active(run)) timer = setTimeout(poll, 750);
    } catch (e) {
      if (current !== page) return;
      error(e);
      if (run && active(run)) timer = setTimeout(poll, 2500);
      else app.innerHTML = '<a href="#home">Return to workspace</a>';
    }
  }
  poll();
}
function watchHistory(current, view, id) {
  if (page !== current || !runs.some(active)) return;
  timer = setTimeout(async () => {
    try {
      const latest = await api("/runs");
      if (current !== page) return;
      error(null);
      if (latest.length !== runs.length || latest.some((r, i) => r.id !== runs[i]?.id || r.status !== runs[i]?.status)) {
        runs = latest;
        if (view === "runs") $(".ledger").innerHTML = runRows(runs);
        else if (view === "project") refreshPlanHistory(id);
        else home();
      }
    } catch (e) {
      if (current === page) error(e);
    }
    watchHistory(current, view, id);
  }, 1800);
}
async function route() {
  clearTimeout(timer);
  const current = ++page;
  const [view, id] = location.hash.slice(1).split("/");
  error(null);
  window.scrollTo(0, 0);
  for (const a of document.querySelectorAll("nav a"))
    a.setAttribute(
      "aria-current",
      a.hash === "#" + (["models", "runs"].includes(view) ? view : "home")
        ? "page"
        : "false",
    );
  app.innerHTML = "<p>Loading workspace…</p>";
  try {
    const first = await api("/projects");
    const result = await Promise.all(
      ["/runs", "/models", "/ideas"].map((path) => api(path)),
    );
    if (page !== current) return;
    [projects, runs, models, ideas] = [first, ...result];
    $("#connection").textContent = "Cloud API · Connected";
    const tools = {app, api, submit, models, providers, esc, options, ideas, error, status};
    if (view === "new" && !id) describe(tools);
    else if (view === "new") create(id);
    else if (["idea", "revise"].includes(view) && /^[a-f0-9]{32}$/.test(id)) {
      const item = await api("/ideas/" + id);
      if (current !== page) return;
      if (view === "idea") {
        const history = await api("/ideas/" + id + "/drafts");
        if (current !== page) return;
        review(tools, item);
        generation(tools, item, history);
      } else describe(tools, item);
    } else if (view === "draft" && /^[a-f0-9]{32}$/.test(id)) {
      monitorDraft(tools, id, () => current === page);
    }
    else if (view === "models")
      modelPage({app, api, submit, models, providers, esc, raw, options, route});
    else if (view === "runs")
      app.innerHTML =
        '<h1>Run history</h1><div class="ledger">' + runRows(runs) + "</div>";
    else if (view === "project" && projects.some((p) => p.id === id)) {
      const plan = await api("/projects/" + id + "/plan", {});
      if (page === current)
        project(
          projects.find((p) => p.id === id),
          plan,
        );
    } else if (view === "run" && /^[a-f0-9]{32}$/.test(id))
      monitor(id, current);
    else home();
    if (["", "home", "runs"].includes(view) || (view === "project" && $("#config")))
      watchHistory(current, view, id);
  } catch (e) {
    if (page !== current) return;
    error(e);
    $("#connection").textContent = "Workspace unavailable";
    app.innerHTML = '<button class="secondary">Retry</button>';
    app.querySelector("button").onclick = route;
  }
}
document.body.insertAdjacentHTML("afterbegin", metal);
window.addEventListener("hashchange", route);
route();
