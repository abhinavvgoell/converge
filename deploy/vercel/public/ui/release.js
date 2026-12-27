// Interactive frames come from the sandbox. Never insert generated DOM here.
export async function releasePanel(tools, path, current, attempts, refresh) {
  const {app, api, esc, models, providers, options, submit} = tools;
  const area = app.querySelector("#release");
  const release = await api(path + "/release");
  if (!current() || !area.isConnected || !release) return;
  const versions = attempts.filter(r => r.status === "verified");
  const selected = versions.find(r => r.id === release.id);
  if (!selected) return refresh();
  const files = Object.keys(release.source);
  const choices = models.filter(m => m.configured);
  const names = Object.fromEntries(choices.map(m => [m.provider, providers[m.provider] + " · " + m.model]));
  const eligible = choices.filter(m => !m.session || m.auto);
  if (eligible.length) names.auto = "Automatic selection";
  const short = r => r.id.slice(0,8);
  const latest = attempts[0];
  area.hidden = false;
  area.innerHTML = `<div class="line">
    <div><strong>Current release · ${short(selected)}</strong>
      <small>${esc(selected.created_at)} UTC · ${files.length} files · ${esc(selected.model)}</small></div>
    <div class="actions"><button id="open-preview" class="primary">Open preview</button>
      <a class="secondary" download href="${path}/verifications/${release.id}/source.zip">Download current ZIP ↓</a></div></div>
    ${latest.change && latest.status !== "verified" ? `<p role="status">Last edit ${esc(latest.status)}. ${esc(latest.stage)} Your selected version is unchanged.</p>` : ""}
    <div id="preview"></div>
    <div id="release-actions">
      <details id="follow-up"><summary>Request a change</summary>
        ${release.history.map(turn=>`<div class="line"><div><strong>You</strong> · ${esc(turn.instruction)}
          <small>Verified change to <code>${esc(turn.target)}</code></small></div></div>`).join("")}
        ${!["create-list-v2","plan-v1"].includes(release.suite) ? "<p>Verify the draft with the current checks before editing.</p>" :
          !choices.length ? '<a class="text-link" href="#models">Connect a model to edit →</a>' :
          `<form>
            <div class="fields">
              <label>File to edit<select name="target">${files.map(p=>`<option>${esc(p)}</option>`).join("")}</select></label>
              <label>Editing model<select name="provider" required><option value="">Select a model</option>${options(names)}</select></label>
            </div>
            <fieldset class="edit-pool" hidden disabled>
              <legend>Models allowed for this edit</legend>
              ${eligible.map(m => `<label class="check"><input type="checkbox" name="candidate" value="${esc(m.provider)}">${esc(names[m.provider])}</label>`).join("")}
              <small>Any checked model may receive the request. Each call uses one model. Enable routing in Models to include a session connection.</small>
            </fieldset>
            <label>What should change?<textarea required name="instruction" minlength="4" maxlength="1200" placeholder="Add a button that clears the form without deleting saved records."></textarea></label>
            <label>Text that should appear on page load (optional)<input name="visible" maxlength="100" placeholder="Clear form"></label>
            <div class="fields">
              <label>Related source<select name="context_mode">
                <option value="standard">Standard excerpts</option>
                <option value="retrieval">Search related files</option>
                <option value="full">All related files</option>
              </select></label>
              <label>Reservation limit (µUSD)<input type="number" name="max_cost_microusd" min="0" step="1" max="10000000000" placeholder="Optional"></label>
              <label hidden>Search budget in bytes<input type="number" name="retrieval_budget" min="64" max="4096" required disabled value="1024"></label>
            </div>
            <small data-mode></small>
            <small>A limit excludes models with unknown rates. It caps the estimated reservation across calls. Your provider determines the final charge.</small>
            <small>Your request, ${release.history.length ? "the earlier requests shown above, " : ""}the selected file and related source go to the model. ${release.saved_checks ? "One model call." : "Up to two calls, including reproducing earlier checks from the brief and plan."} Hosted providers may charge. The current version changes only after checks and ZIP replay pass.</small>
            <button class="primary">Apply edit and verify</button>
          </form>`}
      </details>
      <details id="release-source"><summary>Release files · ${files.length}</summary>
        <div class="source-layout release-tree"><div class="file-list"></div>
          <div><strong></strong><pre tabindex="0"></pre></div></div>
      </details>
      <details id="versions"><summary>Version history · ${versions.length}</summary>
        ${versions.map(r=>`<div class="line"><div><strong>${short(r)} · ${esc(r.created_at)} UTC</strong>
          <small>${r.change ? esc(r.change.target) + " · " + esc(r.change.instruction) : "Verified draft"}</small></div>
          ${r.id===release.id ? '<span class="status verified">Current</span>' :
          `<button class="secondary" data-version="${r.id}">${selected.change?.parent===r.id ? "Roll back" : "Use this version"}</button>`}</div>`).join("")}
      </details>
    </div>
    <small>Original draft and verification reports below. Verifying the original again creates a separate release on success.</small>`;
  const form = area.querySelector("#follow-up form");
  if (form) {
    form.elements.target.value = selected.change?.target || files.find(p=>p.endsWith(".html")) || files[0];
    const pool = form.querySelector(".edit-pool");
    const budget = form.elements.retrieval_budget;
    function updateOptions() {
      pool.hidden = pool.disabled = form.elements.provider.value !== "auto";
      const first = pool.querySelector("input");
      first?.setCustomValidity(!pool.disabled && !pool.querySelector(":checked") ? "Choose an allowed model." : "");
      const mode = form.elements.context_mode.value;
      budget.disabled = budget.parentElement.hidden = mode !== "retrieval";
      form.querySelector("[data-mode]").textContent = {
        standard: "Send short excerpts from related files.",
        retrieval: "Search the selected release using this request and earlier edits. The byte budget includes file and line labels.",
        full: "Send all other release files. An oversized request will stop before the editing call.",
      }[mode] + " The selected file is always sent in full.";
    }
    form.onchange = updateOptions;
    updateOptions();
    form.onsubmit = event => {
      event.preventDefault();
      submit(form.querySelector("button"), async () => {
        const fields = new FormData(form);
        const data = Object.fromEntries(fields);
        delete data.candidate;
        if (data.provider === "auto") {
          data.candidates = eligible.filter(m => fields.getAll("candidate").includes(m.provider))
            .map(({provider, model}) => ({provider, model}));
          data.model = "auto";
        } else {
          data.model = choices.find(m => m.provider === data.provider).model;
        }
        if (data.retrieval_budget) data.retrieval_budget = Number(data.retrieval_budget);
        if (data.max_cost_microusd === "") delete data.max_cost_microusd;
        else data.max_cost_microusd = Number(data.max_cost_microusd);
        await api(path+"/edits", {...data,parent:release.id,approved:true});
        await refresh();
      });
    };
  }
  for (const button of area.querySelectorAll("[data-version]")) {
    button.onclick = () => submit(button, async () => {
      await api(path+"/release",{current:release.id,attempt:button.dataset.version,approved:true});
      await refresh();
    });
  }
  const tree = area.querySelector(".release-tree");
  const folders = new Map([["",tree.querySelector(".file-list")]]);
  for (const file of files) {
    const parts = file.split("/");
    const name = parts.pop();
    let folder = "";
    for (const part of parts) {
      const next = folder + "/" + part;
      if (!folders.has(next)) {
        const details = document.createElement("details");
        details.open = true;
        const summary = document.createElement("summary");
        summary.textContent = part + "/";
        details.append(summary);
        folders.get(folder).append(details);
        folders.set(next,details);
      }
      folder = next;
    }
    const button = document.createElement("button");
    button.textContent = name;
    button.onclick = () => {
      for (const other of tree.querySelectorAll("button")) other.setAttribute("aria-pressed",String(button===other));
      tree.querySelector("strong").textContent = file;
      tree.querySelector("pre").textContent = release.source[file];
      if (form) form.elements.target.value = file;
    };
    if (form?.elements.target.value === file) button.dataset.initial = "true";
    folders.get(folder).append(button);
  }
  (tree.querySelector("[data-initial]") || tree.querySelector("button")).click();
  previewControls(tools,area,path,release.id,current);
}

function previewControls({app,api,error},area,path,attempt,current) {
  const open = area.querySelector("#open-preview");
  const panel = area.querySelector("#preview");
  const actions = area.querySelector("#release-actions");
  const verify = app.querySelector("#verification form");
  const url = path + "/preview";
  let token, busy, timer, expires;
  const alive = () => current() && open.isConnected;
  function reset(message = "") {
    clearTimeout(timer);
    window.removeEventListener("hashchange",leave);
    window.removeEventListener("pagehide",leave);
    token = null;
    panel.textContent = message;
    actions.hidden = false;
    open.disabled = open.hidden = false;
    if (verify) verify.inert = false;
  }
  function leave() {
    if (token) {
      fetch(url+"/input",{method:"POST",keepalive:true,headers:{"Content-Type":"application/json"},
        body:JSON.stringify({token,event:{action:"stop"}})}).catch(()=>{});
    }
    reset();
  }
  async function act(event) {
    if (busy) return;
    busy = true;
    clearTimeout(timer);
    panel.setAttribute("aria-busy","true");
    const stamp = panel.querySelector("small");
    if (stamp) stamp.textContent = event?.action === "stop" ? "Closing preview…" : "Updating…";
    try {
      const result = event
        ? await api(url+"/input",{token,event})
        : await api(url,{attempt,approved:true});
      if (result.closed) return reset();
      token = result.token;
      if (!alive()) return leave();
      if (!event) {
        panel.innerHTML = `<div class="line"><small role="status"></small>
          <button data-event="stop" class="secondary">Close preview</button></div>
          <img draggable="false" alt="Interactive preview of the generated app. Click a field, then use the text box below.">
          <form><input name="text" maxlength="200" required autocomplete="off" aria-label="Text for selected field" placeholder="Text for selected field"><button class="primary">Send text</button></form>
          <div class="actions">
            <button data-key="Tab">Tab</button><button data-key="Enter">Enter</button>
            <button data-key="Control+a">Select all</button><button data-key="Backspace">Backspace</button>
            <button data-scroll="-460">↑ Up</button><button data-scroll="460">↓ Down</button>
            <button data-event="frame">Refresh image</button><button data-event="reload">Reload app</button>
          </div>
          <p>Click inside the image to interact. Select a field before sending text. Use test data only. Closing discards all preview data and unlocks editing.</p>`;
        panel.querySelector("img").onclick = e => {
          const r = e.currentTarget.getBoundingClientRect();
          act({action:"click",x:Math.floor((e.clientX-r.left)*1024/r.width),y:Math.floor((e.clientY-r.top)*640/r.height)});
        };
        panel.querySelector("form").onsubmit = e => {
          e.preventDefault();
          if (busy) return;
          const input = e.currentTarget.elements.text;
          act({action:"type",text:input.value});
          input.value = "";
        };
        for (const button of panel.querySelectorAll("button[data-key],button[data-scroll],button[data-event]")) {
          const {key,scroll,event} = button.dataset;
          button.onclick = () => act(key ? {action:"key",key} : scroll ? {action:"scroll",dy:Number(scroll)} : {action:event});
        }
        window.addEventListener("hashchange",leave,{once:true});
        window.addEventListener("pagehide",leave,{once:true});
      }
      panel.querySelector("img").src = "data:image/png;base64," + result.image;
      panel.querySelector("small").textContent = "Offline Chromium · 60s idle timeout · 5 min maximum";
      timer = setTimeout(()=>reset("Preview expired. Open it again for a fresh session."),Math.min(61000,expires-Date.now()));
    } catch (e) {
      leave();
      if (alive()) error(e);
    } finally {
      panel.removeAttribute("aria-busy");
      busy = false;
    }
  }
  open.onclick = () => {
    error(null);
    expires = Date.now()+300000;
    open.hidden = actions.hidden = true;
    if (verify) verify.inert = true;
    panel.textContent = "Opening an isolated browser…";
    act();
  };
}
