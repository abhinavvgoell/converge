export const services = {
  ollama: "Ollama (local)",
  openai: "OpenAI · GPT",
  anthropic: "Anthropic · Claude",
  deepseek: "DeepSeek",
  gemini: "Google · Gemini",
};

export function modelPage({ app, api, submit, models, providers, esc, raw, options, route }) {
  const active = models.filter((m) => m.session);
  app.innerHTML = `<div class="bar"><h1>Models</h1><small>Local workspace</small></div>
    <div class="layout"><section class="panel">
    <h2>Connect a model</h2>
    <form autocomplete="off">
      <label>Provider<select name="provider">${options(services)}</select></label>
      <label>Model ID<input name="model" required maxlength="120" spellcheck="false"></label>
      <label id="key">API key<input type="password" name="api_key" maxlength="1024" autocomplete="off" spellcheck="false"></label>
      <label class="check"><input type="checkbox" name="auto">Allow automatic routing for starter builds and approved release edits</label>
      <small id="explain"></small><br>
      <button class="primary">Test and connect →</button>
    </form>
    </section><aside class="aside"><h2>This session</h2>
    <p>Keys stay in server memory and expire after one hour of inactivity or a restart. Reconnecting replaces that provider for future requests.</p>
    ${active.map((m) => `<div class="line"><div><strong>${providers[m.provider]}</strong><small>${esc(m.model)} · ${m.auto ? "Auto eligible" : "Manual only"}</small></div>
    <button class="secondary" data-remove="${m.provider}">Disconnect</button></div>`).join("") || "<small>No models connected in this tab.</small>"}
    <h2 class="section-title">Server models</h2>
    <div class="line"><strong>Offline fixture</strong>Starter builds only</div>
    ${models.filter((m) => !m.session).map((m) => `<details><summary>${providers[m.provider]} · ${esc(m.configured ? m.model : "Unavailable")}</summary>${m.configured ? raw(m.profile) : esc(m.reason)}</details>`).join("")}
    </aside></div>`;
  const f = app.querySelector("form");
  const {provider, model, api_key: key, auto} = f.elements;
  provider.onchange = () => {
    const local = provider.value === "ollama";
    const existing = active.find((m) => m.provider === provider.value);
    model.value = existing?.model || (local ? "qwen2.5-coder:3b" : "");
    model.placeholder = "Exact ID from your provider";
    key.value = "";
    key.disabled = local;
    key.required = !local;
    key.parentElement.hidden = local;
    auto.checked = existing?.auto || false;
    f.querySelector("small").textContent = local
      ? "Tests the selected model on this computer at port 11434. Install the model in Ollama first."
      : "Sends one short JSON test to this provider. Usage may be billed. Connected models receive the briefs or source you assign to them.";
  };
  provider.onchange();
  f.onsubmit = (event) => {
    event.preventDefault();
    const button = f.querySelector("button");
    submit(button, async () => {
      const body = {provider: provider.value, model: model.value.trim(), auto: auto.checked, api_key: key.value.trim()};
      key.value = "";
      button.textContent = provider.value === "ollama" ? "Loading local model…" : "Testing connection…";
      try {
        const result = await api("/connections", body);
        sessionStorage.setItem("convergeSession", result.session);
        if (f.isConnected) await route();
      } finally {
        button.textContent = "Test and connect →";
      }
    });
  };
  for (const b of app.querySelectorAll("[data-remove]")) {
    b.onclick = () => submit(b, async () => {
      await api("/connections/" + b.dataset.remove + "/remove", {});
      if (active.length === 1) sessionStorage.removeItem("convergeSession");
      if (b.isConnected) await route();
    });
  }
}
