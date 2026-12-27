const tabs = (idea) => `<div class="actions switcher">
  <a href="#new" aria-current="${idea ? "page" : "false"}">Describe an idea</a>
  <a href="#new/starter" aria-current="${idea ? "false" : "page"}">Build a starter</a></div>`;

export const starterTabs = tabs(false);
let draft;

export function ideaList(ideas, esc) {
  return ideas.map((item) =>
    `<a class="line" href="#idea/${item.id}"><div><strong>${esc(item.title)}</strong>
    <small>${item.parent ? "Revision" : "Plan"} · ${item.created_at} UTC · ${esc(item.model)}</small></div>Review →</a>`
  ).join("");
}

export function describe({app, models, esc, providers, options, api, submit}, parent) {
  const available = {};
  for (const m of models.filter((m) => m.configured).sort((a,b) => Number(Boolean(b.session)) - Number(Boolean(a.session))))
    available[m.provider] = providers[m.provider] + " · " + m.model;
  const ready = Object.keys(available).length > 0;
  app.innerHTML = `<div class="bar"><h1>${parent ? "Revise plan" : "New project"}</h1>
    ${parent ? `<a href="#idea/${parent.id}">← Previous plan</a>` : tabs(true)}</div>
    <div class="layout"><section class="panel">
    <form><label>What should the app do?
    <textarea name="brief" rows="9" minlength="10" maxlength="4000" required placeholder="Describe the users, what they need to do, and what success looks like."></textarea></label>
    <label>Planning model<select name="provider" required ${ready ? "" : "disabled"}>${ready ? options(available) : "<option>Connect a model first</option>"}</select></label>
    <a class="text-link" href="#models">Manage models →</a>
    <p id="destination"></p>
    <button class="primary" ${ready ? "" : "disabled"}>${parent ? "Save new revision" : "Generate plan"} →</button>
    <small role="status" class="progress"></small></form></section>
    <aside class="aside"><h2>Plan an original app</h2>
    <p>Get a project design with features, data, API routes, file assignments and acceptance checks. Review, revise or download it as JSON.</p>
    <h3>Target stack</h3><p>FastAPI, SQLite, HTML, CSS and JavaScript.</p>
    <h3>After review</h3><p>Approve your plan to generate a source draft. For a runnable, tested example choose a starter.</p>
    <a class="secondary" href="#new/starter">Choose a starter →</a></aside></div>`;
  const form = app.querySelector("form");
  const {brief, provider} = form.elements;
  const id = parent?.id || "";
  brief.value = draft?.id === id ? draft.text : parent?.brief || "";
  brief.oninput = () => { draft = {id, text: brief.value}; };
  if (parent && available[parent.provider]) provider.value = parent.provider;
  provider.onchange = () => {
    form.querySelector("#destination").textContent = !ready
      ? "Connect Ollama locally or use your own API key in Models."
      : (provider.value === "ollama" ? "Ollama processes the brief locally." : "The selected provider receives your brief. Charges may apply.") +
        " Up to two requests. The brief and plan are saved on this computer. Leave out secrets.";
  };
  provider.onchange();
  form.onsubmit = (e) => {
    e.preventDefault();
    const button = form.querySelector("button");
    submit(button, async () => {
      const status = form.querySelector(".progress");
      status.textContent = "Planning features, files and checks… This can take a few minutes.";
      brief.readOnly = provider.disabled = true;
      try {
        const plan = await api("/ideas", {brief: brief.value.trim(), provider: provider.value, parent: id || null});
        if (form.isConnected) draft = undefined;
        return "idea/" + plan.id;
      } finally {
        status.textContent = "";
        brief.readOnly = provider.disabled = false;
      }
    });
  };
}

export function review({app, esc, providers, ideas}, item) {
  const p = item.plan;
  const list = (title, rows) => rows.length ? `<section class="design-list"><h2>${title}</h2>
    <ul>${rows.map((row) => `<li>${esc(row)}</li>`).join("")}</ul></section>` : "";
  const children = ideas.filter((i) => i.parent === item.id);
  app.innerHTML = `<div class="bar"><div><small>Project plan · ${item.created_at} UTC</small>
    <h1>${esc(p.title)}</h1><p>${esc(p.summary)}</p></div>
    <div class="actions"><button class="secondary" id="export">Download JSON ↓</button>
    <a class="primary" href="#revise/${item.id}">Revise brief →</a></div></div>
    <div class="layout"><section class="panel">
    ${list("Features",p.features)}
    <h2>Work assignments</h2>
    ${p.tasks.map((t) => `<section class="assignment">
      <small>${esc(t.role.toUpperCase())} · ${esc(t.id)}</small>
      <h3>${esc(t.description)}</h3>
      <div>${t.files.map((path) => `<code>${esc(path)}</code>`).join(" ")}</div>
      <small>${t.depends_on.length ? "Requires " + esc(t.depends_on.join(", ")) : "Can start independently"}</small>
    </section>`).join("")}
    ${list("Acceptance checks",p.acceptance)}
    </section><aside class="aside"><section id="generation"></section><h2 class="section-title">Original brief</h2><p class="brief">${esc(item.brief)}</p>
    <small>${providers[item.provider]} · ${esc(item.model)} · ${item.calls} request${item.calls === 1 ? "" : "s"}</small>
    ${item.layout === "compact" ? "<p>Compact plan · The first response failed validation. Converge assigned files and dependencies to the revised design.</p>" : ""}

    <h3>Target stack</h3><p>${esc(item.stack.join(" · "))}</p>
    ${list("Data model",p.entities)}${list("API routes",p.endpoints)}${list("Assumptions",p.assumptions)}
    ${item.parent ? `<a href="#idea/${item.parent}" class="text-link">← Previous revision</a>` : ""}
    ${children.length ? "<h3>Later revisions</h3>" + ideaList(children,esc) : ""}
    </aside></div>`;
  app.querySelector("#export").onclick = () => {
    const a = document.createElement("a");
    a.download = "converge-plan-" + item.id.slice(0,8) + ".json";
    a.href = URL.createObjectURL(new Blob([JSON.stringify(item,null,2)], {type:"application/json"}));
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  };
}
