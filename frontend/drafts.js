import { verificationPanel } from "./verification.js";

// Render source as text on the trusted workspace origin.
export function generation(tools, item, history) {
  const {app, api, submit, models, providers, options, esc} = tools;
  const available = models.filter((m) => m.configured);
  const files = item.plan.tasks.flatMap((t) => t.files);
  const roles = [...new Set(item.plan.tasks.map((t) => t.role))];
  const busy = history.find((d) => d.status === "generating");
  const scope = files.length <= 12;
  const panel = app.querySelector("#generation");
  const choices = Object.fromEntries(available.map((m) =>
    [m.provider, providers[m.provider] + " · " + m.model]));
  panel.innerHTML = `
    <h2>Generate source</h2>
    <p>Review ${item.plan.tasks.length} assignments across ${files.length} files. Parallel mode can run two independent tasks together. Workers sharing a local model server take turns. Drafts are unverified.</p>
    ${!scope ? '<p>Revise the plan to use at most 12 files.</p>'
      : busy ? `<a class="primary" href="#draft/${busy.id}">Monitor draft →</a>`
      : !available.length ? '<a class="secondary" href="#models">Connect a coding model →</a>'
      : `<form>
        <label>Execution<select name="mode">
          <option value="parallel">Parallel workers</option>
          <option value="single">One task at a time</option>
        </select></label>
        <label>Default model<select name="provider" required>
          <option value="">Select a model</option>${options(choices)}
        </select></label>
        <details class="role-models">
          <summary>Assign models by role</summary>
          ${roles.map((role) => `<label>${esc(role[0].toUpperCase()+role.slice(1))}
            <select name="${esc(role)}"><option value="">Use default</option>${options(choices)}</select></label>`).join("")}
          <a class="text-link" href="#models">Manage connections →</a>
        </details>
        <small id="consent"></small>
        <button class="primary" disabled>Approve revision and generate →</button>
      </form>`}
    ${history.length ? '<h3 class="section-title">Source drafts</h3>' : ""}
    ${history.map((d) => `<a class="line" href="#draft/${d.id}"><div><strong>${esc(d.model)}</strong>
      <small>${d.created_at} UTC · ${d.mode === "parallel" ? "Parallel" : "Serial"} · ${d.completed.length} / ${d.files.length} files</small></div>
      ${tools.status(d)}</a>`).join("")}`;
  if (busy) {
    const refresh = async () => {
      if (!panel.isConnected) return;
      try {
        const next = await api("/ideas/" + item.id + "/drafts");
        if (!panel.isConnected) return;
        tools.error(null);
        generation(tools, item, next);
      } catch (e) {
        if (panel.isConnected) {
          tools.error(e);
          setTimeout(refresh, 5000);
        }
      }
    };
    setTimeout(refresh, 3000);
  }
  const form = panel.querySelector("form");
  if (!form) return;
  const field = form.elements.provider;
  const button = form.querySelector("button");
  const choice = (value) => {
    const {provider, model} = available.find((m) => m.provider === value);
    return {provider, model};
  };
  const selection = (role) => form.elements.namedItem(role).value;
  form.onchange = () => {
    const selected = [...new Set(roles.map((role) => selection(role) || field.value))].filter(Boolean);
    const where = selected.length && selected.every((p) => p === "ollama")
      ? "Local inference." : "Provider charges may apply.";
    const names = selected.map((p) => choices[p]).join(", ");
    button.disabled = !field.value;
    panel.querySelector("#consent").textContent =
      `Selected models receive your brief, plan and source excerpts. Up to ${files.length + 4} calls total. ${where} ${names}`;
  };
  const prior = available.find((m) => m.provider === item.provider && m.model === item.model);
  if (prior) field.value = prior.provider;
  form.onchange();
  form.onsubmit = (event) => {
    event.preventDefault();
    submit(button,async () => {
      const overrides = roles.filter(selection).map((role) => [role, choice(selection(role))]);
      const result = await api("/ideas/"+item.id+"/drafts",{
        ...choice(field.value), approved:true, mode:form.elements.mode.value,
        roles:Object.fromEntries(overrides),
      });
      return "draft/" + result.id;
    });
  };
}

async function startupPanel({app, api, submit, error}, path, current) {
  const panel = app.querySelector("#startup");
  const button = panel.querySelector("button");
  const report = panel.querySelector("[role=status]");
  const result = panel.querySelector("strong");
  const detail = panel.querySelector("p");
  const stamp = panel.querySelector("small");
  const titles = {
    started: "Homepage responded", dependency: "Dependency rejected",
    syntax: "Python syntax error", startup: "App failed to start",
    homepage: "Homepage check failed", timeout: "Time limit reached",
    unavailable: "Sandbox unavailable",
  };
  function display(data) {
    result.textContent = titles[data.outcome];
    report.dataset.outcome = data.outcome;
    detail.textContent = data.detail;
    stamp.textContent = data.entry + " · " + new Date(data.checked_at).toLocaleString();
    button.textContent = "Check again";
  }
  try {
    const latest = await api(path + "/startup");
    if (current() && latest) display(latest);
  } catch (e) {
    if (current()) error(e);
  }
  button.disabled = false;
  button.onclick = () => submit(button, async () => {
    const prior = button.textContent;
    button.textContent = "Checking…";
    panel.setAttribute("aria-busy","true");
    try {
      const latest = await api(path + "/startup", {approved:true});
      if (current()) display(latest);
    } finally {
      panel.removeAttribute("aria-busy");
      if (button.textContent === "Checking…") button.textContent = prior;
    }
  });
}

export function monitorDraft(tools, id, current) {
  const {app, api, submit, esc, providers, error, status} = tools;
  const path = "/drafts/" + id;
  let closed = false;
  function display(d) {
    const working = d.status === "generating";
    const generated = d.status === "generated";
    const resumable = d.status === "interrupted" && d.contract;
    const writing = d.active ? Object.values(d.active) : [d.current].filter(Boolean);
    const workers = (d.workers || []).map((w) => {
      const target = Object.hasOwn(d.active || {}, w.id) ? d.active[w.id] : null;
      const finished = w.files.every((name) => d.completed.includes(name));
      const step = target ? "Writing " + target : finished ? "Completed" :
        working ? "Waiting" : resumable ? "Pending" : "Stopped";
      return `<div class="line"><div><strong>Wave ${w.wave} · ${esc(w.role)}</strong>
        <small>${esc(w.id)} · ${esc(providers[w.provider])} · ${esc(w.model)}</small></div>
        <span class="status ${target ? "generating" : finished ? "generated" : ""}">${esc(step)}</span></div>`;
    }).join("");
    const description = generated ? "Unverified source. Check startup to run this draft in a temporary offline Docker container for up to 20 seconds."
      : working ? "You can leave this page and return from the plan. Files are saved together when their assignment finishes."
      : resumable ? "Generation was interrupted. Resume with the same models to keep completed assignments. Unfinished assignments restart and earlier calls still count."
      : "The draft ended without saving partial files. Return to the plan to start another draft.";
    app.innerHTML = `<div class="bar">
      <div><h1>Source draft</h1><p>${esc(providers[d.provider])} · ${esc(d.model)} · ${d.created_at} UTC</p></div>
      <div class="actions">${status(d)}<a class="secondary" href="#idea/${d.idea_id}">View plan →</a>
      ${working ? '<button id="stop-draft" class="secondary">Cancel generation</button>' : ""}</div>
      </div>
      ${generated ? '<section id="release" hidden></section>' : ""}
      <div class="layout source-layout">
        <aside class="panel">
          <h2>${d.completed.length} of ${d.files.length} files</h2>
          <p>${d.calls} of ${d.limit} calls${d.resumes ? " · Resumed " + d.resumes + "×" : ""}</p>
          <div class="file-list">${d.files.map((name,i) =>
            generated ? `<button data-file="${i}">${esc(name)}</button>`
              : `<div class="line"><code>${esc(name)}</code><small>${d.completed.includes(name) ? "Written" : writing.includes(name) ? "Writing…" : working || resumable ? "Pending" : "Skipped"}</small></div>`
          ).join("")}</div>
          <details><summary>Tool activity</summary><p>${esc(d.tools.join(" → ") || "Awaiting response")}</p></details>
        </aside>
        <section class="panel"><p>${description}</p>
          ${generated ? `<div id="startup" class="line">
            <div role="status"><strong>Startup check</strong>
              <p>Launch FastAPI and request the homepage. The container is removed after the check.</p><small></small>
            </div><button class="secondary" disabled>Check startup</button>
          </div><section id="verification"></section>` : ""}
          ${workers ? `<details class="draft-team" ${generated ? "" : "open"}>
            <summary>${d.mode === "parallel" ? "Parallel" : "Serial"} · ${d.workers.length} assignments</summary>
            ${workers}<small>Contract ${esc(d.contract.slice(0,12))}</small></details>` : ""}
          ${resumable ? `<p>The listed models receive your brief, plan and source excerpts. Up to ${d.limit-d.calls} more calls. Provider charges may apply.</p>
            <div class="actions"><button class="primary" id="resume-draft">Approve and resume</button>
            <a href="#models" class="text-link">Reconnect models →</a></div>` : ""}
          ${d.error ? `<p class="notice">${esc(d.error)}</p>` : ""}
          ${generated ? '<h2 id="filename"></h2><pre tabindex="0"></pre>'
          : working ? `<h2 role="status">${writing.length ? "Writing " + esc(writing.join(" and ")) : "Preparing assignments…"}</h2>` : ""}
        </section>
      </div>`;
    if (generated) {
      startupPanel(tools, path, current);
      verificationPanel(tools, path, current);
      const buttons = app.querySelectorAll("[data-file]");
      for (const b of buttons) b.onclick = () => {
        for (const other of buttons) other.setAttribute("aria-pressed",String(other === b));
        const name = d.files[Number(b.dataset.file)];
        app.querySelector("#filename").textContent = name;
        const pre = app.querySelector("#filename + pre");
        pre.textContent = d.source[name];
        pre.scrollTop = pre.scrollLeft = 0;
      };
      buttons[0].click();
    }
    if (resumable) {
      const button = app.querySelector("#resume-draft");
      button.onclick = () => submit(button, async () => {
        const {provider,model,mode,roles} = d;
        await api(path+"/resume",{approved:true,provider,model,mode,roles});
        if (current()) await poll();
      });
    }
    if (working) {
      const button = app.querySelector("#stop-draft");
      button.onclick = () => submit(button, async () => {
        const result = await api(path+"/cancel",{});
        closed = true;
        if (current()) display(result);
      });
    }
  }
  let last = "";
  async function poll() {
    if (closed || !current()) return;
    try {
      const d = await api(path);
      if (closed || !current()) return;
      const revision = [d.status, d.calls, d.completed.length, d.resumes].join("-");
      error(null);
      if (last !== revision) display(d);
      last = revision;
      if (d.status === "generating") setTimeout(poll, 1400);
    } catch (e) {
      if (closed || !current()) return;
      error(e);
      if (last) setTimeout(poll, 3500);
      else app.innerHTML = '<a class="secondary" href="#home">Back to workspace</a>';
    }
  }
  poll();
}
