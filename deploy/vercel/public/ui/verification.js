import { releasePanel } from "./release.js";

// A release can contain repairs. Keep it distinct from the immutable source viewer.
export function verificationPanel(tools, path, current) {
  const {app, models, providers, api, esc, error, submit, options, status} = tools;
  const panel = app.querySelector("#verification");
  const url = path + "/verifications";
  const choices = models.filter((m) => m.configured);
  const modelNames = Object.fromEntries(choices.map((m) =>
    [m.provider, providers[m.provider] + " · " + m.model]));
  panel.innerHTML = `<h2>Verify and export</h2>
    <p>Automatic checks use the record form test for a single GET and POST pair on the same path. Other APIs use a scenario based on the plan. A release requires a clean ZIP replay.</p>
    <div id="checks" aria-live="polite"></div>
    ${choices.length ? `<form hidden>
      <div class="fields">
        <label>Verification model<select required name="provider">
          <option value="">Select a model</option>${options(modelNames)}</select></label>
        <label>Workflow<select name="suite">
          <option value="auto">Automatic</option>
          <option value="plan">Plan scenario</option>
          <option value="records">Create and list</option></select></label>
        <label>Repair limit<select name="repairs">
          <option value="0">Check only</option><option value="1">One repair</option>
          <option value="2">Up to two repairs</option></select></label>
      </div>
      <small id="verification-consent"></small>
      <button class="primary" disabled>Verify workflow</button>
    </form>` : '<a class="text-link" href="#models">Connect a model to verify →</a>'}`;
  const log = panel.querySelector("#checks");
  const form = panel.querySelector("form");

  function coverage({scope, suite}) {
    if (!scope) return "";
    if (suite === "plan-v1") {
      const steps = scope.steps.map((s) =>
        `<li>Requirement ${esc(s.criterion)} · <code>${esc(s.method)} ${esc(s.path)}</code>
          → HTTP ${esc(s.status)}${s.fields.length ? " · " + esc(s.fields.join(", ")) : ""}</li>`
      ).join("");
      return `<details><summary>Plan scenario · ${scope.steps.length} API step${scope.steps.length === 1 ? "" : "s"} · ${scope.actions.length} browser action${scope.actions.length === 1 ? "" : "s"}</summary>
        <strong>Requirements</strong><ol>${scope.criteria.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>
        <strong>Expected responses</strong><ol>${steps}</ol>
        <small>Browser · ${esc(scope.actions.join(" → "))}</small>
        <small>The model proposed one scenario. A pass covers only these examples.</small></details>`;
    }
    return `<small>POST ${esc(scope.post)} · GET ${esc(scope.get)} · Display ${esc(scope.display)} · Reject ${esc(scope.reject)}</small>
      <small>${suite === "create-list-v2" ? "Includes a check for consistent row text after reload." : "Earlier test version. Display consistency was unchecked."}</small>`;
  }

  function editReport(r) {
    if (!r.usage) return "";
    const c = r.context;
    const money = n => n == null ? "unknown" : esc(n) + " µUSD";
    const cap = r.change.max_cost_microusd;
    return `<details class="edit-report"><summary>Source and usage · ${esc(r.change.context_mode)} · ${r.provider === "auto" ? "automatic" : "fixed"}</summary>
      <small>Reservation limit · ${cap == null ? "none" : money(cap)}</small>
      ${c.target ? `<small>Full target · ${esc(c.target)} · ${esc(c.target_bytes)} bytes</small>` : ""}
      ${c.ranges ? `<small>Related source · ${esc(c.source_bytes)} bytes${c.byte_limit ? " of " + esc(c.byte_limit) : ""}</small>
        ${c.ranges.map(s => `<small><code>${esc(s.path)}</code> · lines ${esc(s.start)}–${esc(s.end)}</small>`).join("") || "<small>No matching excerpts fit.</small>"}` : ""}
      ${r.usage.map(u=>`<div class="line"><div><strong>${esc(u.phase)} · ${esc(u.status)}</strong>
        ${u.provider ? `<small>${esc(u.provider)} · ${esc(u.model)} · ${esc(u.tag)}</small>
          <small>Input tokens ${esc(u.prompt_tokens ?? "unknown")} · Output tokens ${esc(u.completion_tokens ?? "unknown")}</small>
          <small>Reserved ${money(u.reserved_microusd)} · Estimated cost ${money(u.estimated_microusd)}</small>` : ""}
      </div></div>`).join("")}</details>`;
  }

  function report(r, index) {
    const history = r.checks.map((check, i) => {
      const fix = r.repairs[i];
      return `<li>${check.phase === "replay" ? "ZIP replay" : "Check " + (i+1)} · ${esc(check.detail)}
        ${fix ? `<small>Repair assigned to ${esc(fix.role)} · ${esc(fix.task)} · <code>${esc(fix.path)}</code></small>` : ""}</li>`;
    }).join("");
    const summary = `<div class="line">
      <div><strong>${esc(r.stage)}</strong>
        <small>${esc(r.created_at)} UTC · ${esc(r.model)} · ${r.repairs.length} of ${r.limit} repairs</small></div>
      ${status(r)}</div>
      ${r.change ? `<p>Edit to <code>${esc(r.change.target)}</code> from ${esc(r.change.parent.slice(0,8))} · ${esc(r.change.instruction)}</p>
        ${r.change.visible ? `<small>Expected text · ${esc(r.change.visible)}</small>` : ""}` : ""}
      ${editReport(r)}
      ${coverage(r)}
      ${history ? `<ol>${history}</ol>` : ""}
      ${r.status === "verified" ? `<a download class="primary" href="${url}/${r.id}/source.zip">Download ${r.suite ? "verified" : "earlier"} ZIP ↓</a>
        <small>Only the tested workflow passed. The archive includes any repairs. Original files below remain unchanged.</small>
        <small>SHA-256 · ${esc(r.sha256)}</small>` : ""}`;
    return index ? `<details><summary>${esc(r.created_at)} UTC · ${esc(r.status)}</summary>${summary}</details>` : summary;
  }

  async function refresh() {
    if (!current() || !panel.isConnected) return;
    try {
      const attempts = await api(url);
      if (!current() || !panel.isConnected) return;
      const busy = attempts.some((r) => r.status === "running");
      log.innerHTML = attempts.map(report).join("");
      if (form) form.hidden = busy;
      if (busy) {
        const area = app.querySelector("#release");
        area.hidden = false;
        area.textContent = attempts.find((r) => r.status === "running").stage + "  ...";
        setTimeout(refresh, 1800);
      } else if (attempts.some((r) => r.status === "verified")) {
        await releasePanel(tools, path, current, attempts, refresh);
      }
    } catch (e) {
      if (current()) {
        error(e);
        setTimeout(refresh, 5000);
      }
    }
  }
  if (form) {
    const button = form.querySelector("button");
    const field = form.elements.provider;
    form.onchange = () => {
      const limit = Number(form.elements.repairs.value);
      button.disabled = !field.value;
      button.textContent = limit ? "Verify and repair" : "Verify workflow";
      const cost = field.value === "ollama" ? "Local inference." : "Provider charges may apply.";
      form.querySelector("small").textContent =
        `The model receives your brief and requirements${limit ? ", plus relevant source for repairs" : ""}. Up to ${limit+1} model call${limit ? "s" : ""}. ${cost} Checks run in offline Docker.`;
    };
    form.onchange();
    form.onsubmit = (event) => {
      event.preventDefault();
      submit(button, async () => {
        const {provider, model} = choices.find((m) => m.provider === field.value);
        await api(url, {provider,model,approved:true,suite:form.elements.suite.value,repairs:Number(form.elements.repairs.value)});
        await refresh();
      });
    };
  }
  refresh();
}
