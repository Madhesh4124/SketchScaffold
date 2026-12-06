"use strict";
const $ = (id) => document.getElementById(id);
const state = { model: "minimax", image: null, mime: null, graph: null, result: null, busy: false, live: false, available: {}, imageURL: null, pendingEdits: false };
const modelNames = { minimax: "MiniMax M3.1 Flash", gemini: "Gemini Flash Lite" };
function notice(text, error = false) { $("notice").textContent = text; $("notice").classList.toggle("error", error); $("notice").hidden = !text; }
function controls() {
  $("parse").disabled = state.busy || !state.image || !state.live || !state.available[state.model];
  $("compare").disabled = state.busy || state.pendingEdits || !state.graph || !state.image || !state.live || !state.available[state.model];
  $("regenerate").disabled = state.busy || !state.graph;
  $("download").disabled = state.busy || !state.result;
  $("upload").disabled = state.busy;
  $("remove-upload").disabled = state.busy;
  document.querySelectorAll("[data-model], .example").forEach(b => { b.disabled = state.busy; });
  $("workspace").setAttribute("aria-busy", String(state.busy));
  $("graph-json").disabled = state.busy || !state.graph;
  $("compare").title = state.pendingEdits ? "Validate and regenerate your pending JSON edits before comparing." : "";
}
async function api(path, data) {
  const response = await fetch(path, data === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "The request could not finish.");
  return result;
}
async function run(task, message) {
  if (state.busy) return;
  state.busy = true; controls(); notice(message);
  try { await task(); } catch (error) { notice(error.message || "Something went wrong. Try a saved example.", true); }
  finally { state.busy = false; controls(); }
}
function tab(name, focus = false) {
  document.querySelectorAll("[data-tab]").forEach(b => {
    const active = b.dataset.tab === name;
    b.setAttribute("aria-selected", String(active)); b.tabIndex = active ? 0 : -1;
    $(b.dataset.tab + "-panel").hidden = !active;
    if (active && focus) b.focus();
  });
}
document.querySelectorAll("[data-tab]").forEach(b => {
  b.addEventListener("click", () => tab(b.dataset.tab));
  b.addEventListener("keydown", event => {
    const names = ["graph", "compose", "diff", "json"];
    let index = names.indexOf(b.dataset.tab);
    if (event.key === "ArrowRight") index = (index + 1) % names.length;
    else if (event.key === "ArrowLeft") index = (index + names.length - 1) % names.length;
    else if (event.key === "Home") index = 0;
    else if (event.key === "End") index = names.length - 1;
    else return;
    event.preventDefault(); tab(names[index], true);
  });
});
document.querySelectorAll("[data-model]").forEach(button => button.addEventListener("click", () => {
  state.model = button.dataset.model;
  document.querySelectorAll("[data-model]").forEach(b => b.setAttribute("aria-pressed", String(b === button)));
  $("model-help").textContent = state.available[state.model] === false ? modelNames[state.model] + " is unavailable on this server. Try the other model or a saved example." : modelNames[state.model] + " is selected for your next live run.";
  controls();
}));
function clearResult() {
  state.graph = null; state.result = null; state.pendingEdits = false;
  $("graph-image").hidden = true; $("graph-image").removeAttribute("src"); $("empty").hidden = false;
  $("compose-code").textContent = "Your generated Compose will appear here.";
  $("graph-json").value = ""; $("graph-json").disabled = true;
  $("node-count").textContent = "—"; $("provenance").textContent = "02 / OUTPUT";
  $("result-description").textContent = "Ready for your next sketch.";
  $("graph-stats").textContent = "FastAPI stubs, Redis, and Postgres";
  $("diff-model").textContent = "Live comparison uses your selected model and consumes API quota.";
  $("edit-status").textContent = ""; renderDiff(null); controls();
}
async function setFile(file) {
  if (!file || state.busy) return;
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type) || file.size > 12 * 1024 * 1024) {
    notice("Choose a PNG, JPG, or WebP image no larger than 12 MiB.", true); return;
  }
  state.image = null; state.mime = null; clearResult();
  const reader = new FileReader();
  reader.onload = () => {
    state.image = String(reader.result).split(",")[1]; state.mime = file.type;
    if (state.imageURL) URL.revokeObjectURL(state.imageURL);
    state.imageURL = URL.createObjectURL(file); $("uploaded-image").src = state.imageURL;
    $("file-name").textContent = file.name; $("upload-preview").hidden = false; $("dropzone").hidden = true;
    document.querySelectorAll(".example").forEach(b => b.setAttribute("aria-pressed", "false"));
    notice("Image ready. Choose a model and parse when you're ready."); controls();
  };
  reader.onerror = () => notice("The image could not be read. Choose it again.", true);
  reader.readAsDataURL(file);
}
$("upload").addEventListener("change", event => setFile(event.target.files[0]));
$("dropzone").addEventListener("dragover", event => { event.preventDefault(); $("dropzone").classList.add("dragover"); });
$("dropzone").addEventListener("dragleave", () => $("dropzone").classList.remove("dragover"));
$("dropzone").addEventListener("drop", event => { event.preventDefault(); $("dropzone").classList.remove("dragover"); setFile(event.dataTransfer.files[0]); });
$("remove-upload").addEventListener("click", () => {
  state.image = null; state.mime = null; $("upload").value = "";
  if (state.imageURL) URL.revokeObjectURL(state.imageURL);
  state.imageURL = null; $("uploaded-image").removeAttribute("src");
  $("upload-preview").hidden = true; $("dropzone").hidden = false; clearResult(); notice("");
});
function showResult(result) {
  state.result = result; state.graph = result.graph; state.pendingEdits = false;
  $("graph-image").src = result.rendered_url || "data:image/png;base64," + result.rendered_base64;
  $("graph-image").hidden = false; $("empty").hidden = true;
  $("compose-code").textContent = result.compose_yaml;
  $("graph-json").value = JSON.stringify(result.graph, null, 2); $("graph-json").disabled = false;
  $("node-count").textContent = result.graph.nodes.length;
  const origin = result.provenance === "cached" ? "SAVED EXAMPLE" : result.provenance === "edited" ? "MANUALLY EDITED" : "LIVE RESULT";
  $("provenance").textContent = origin;
  $("result-description").textContent = result.model ? result.model + (result.provenance === "cached" ? " · cached parse" : " · live parse") : "Validated edits · zero model calls";
  $("graph-stats").textContent = result.graph.nodes.length + (result.graph.nodes.length === 1 ? " service · " : " services · ") + result.graph.edges.length + (result.graph.edges.length === 1 ? " connection" : " connections");
  $("edit-status").textContent = "";
  $("diff-model").textContent = result.diff_model ? result.diff_model + " · cached comparison" : "Live comparison uses your selected model and consumes API quota.";
  renderDiff(result.diff); controls();
}
function renderDiff(report) {
  const root = $("diff-results"); root.replaceChildren();
  if (!report) { const p = document.createElement("p"); p.className = "diff-empty"; p.textContent = "No comparison for this graph yet. Run a visual comparison after reviewing the parsed graph."; root.append(p); return; }
  const summary = document.createElement("p"); summary.className = "result-tip"; summary.textContent = report.summary || "Review these claims against your original sketch."; root.append(summary);
  for (const [key, label] of [["missed_nodes", "Possibly missed services"], ["extra_nodes", "Possibly extra services"], ["misread_arrows", "Connections to review"], ["uncertain_observations", "Uncertain observations"]]) {
    const values = report[key] || [];
    const section = document.createElement("section"); section.className = "diff-section";
    const heading = document.createElement("h4"); heading.textContent = label + " · " + values.length; section.append(heading);
    const list = document.createElement("ul");
    for (const claim of values) { const li = document.createElement("li"); li.textContent = typeof claim === "string" ? claim : JSON.stringify(claim); list.append(li); }
    if (!values.length) { const p = document.createElement("p"); p.className = "caption"; p.textContent = "No claims reported. This does not establish correctness."; section.append(p); }
    section.append(list); root.append(section);
  }
  if (report.discarded_claims?.length) {
    const details = document.createElement("details"); details.className = "diff-section";
    const summary = document.createElement("summary"); summary.textContent = report.discarded_claims.length + " claims discarded by graph-consistency checks";
    const pre = document.createElement("pre"); pre.textContent = JSON.stringify(report.discarded_claims, null, 2); details.append(summary, pre); root.append(details);
  }
}
$("parse").addEventListener("click", () => run(async () => {
  const selected = state.model;
  const result = await api("/api/parse", { image_base64: state.image, mime_type: state.mime, model: selected });
  showResult(result); tab("graph"); notice("Parsed with " + modelNames[selected] + ". Review the graph, then run a visual comparison.");
}, "Parsing with " + modelNames[state.model] + "… This can take up to two minutes."));
$("compare").addEventListener("click", () => {
  if (state.pendingEdits) { notice("Validate and regenerate your pending JSON edits before running a comparison.", true); tab("json"); return; }
  run(async () => {
  const selected = state.model;
  const result = await api("/api/diff", { image_base64: state.image, mime_type: state.mime, model: selected, graph: state.graph });
  state.result.diff = result.report; state.result.diff_model = result.model;
  renderDiff(result.report); $("diff-model").textContent = result.model + " · live comparison";
  notice("Comparison complete. Claims are suggestions for your review.");
}, "Comparing the original sketch with " + modelNames[state.model] + "…");
});
$("regenerate").addEventListener("click", () => run(async () => {
  let graph;
  try { graph = JSON.parse($("graph-json").value); } catch { throw new Error("The graph must be valid JSON. Check commas, quotes, and brackets."); }
  const result = await api("/api/regenerate", { graph }); showResult(result); tab("graph");
  notice("Graph and Compose regenerated. The previous diff was cleared because the graph changed. No model calls used.");
}, "Validating your graph and regenerating the preview…"));
$("graph-json").addEventListener("input", () => {
  const wasPending = state.pendingEdits;
  try { state.pendingEdits = JSON.stringify(JSON.parse($("graph-json").value)) !== JSON.stringify(state.graph); }
  catch { state.pendingEdits = true; }
  $("edit-status").textContent = state.pendingEdits ? "Edits are pending. Validate and regenerate to apply them. Comparison uses the applied graph and is paused until you apply or revert these edits." : "";
  if (state.pendingEdits && !wasPending) notice("Graph JSON has unapplied edits. Validate and regenerate before comparing.");
  else if (!state.pendingEdits && wasPending) notice("Edits reverted. Comparison will use the applied graph.");
  controls();
});
$("download").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([state.result.compose_yaml], { type: "text/yaml" }));
  const anchor = document.createElement("a"); anchor.href = url; anchor.download = "compose.yaml"; anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
});
async function initialize() {
  try {
    const options = await api("/api/options"); state.live = options.live_enabled;
    options.models.forEach(m => { state.available[m.id] = m.available; });
    if (!state.available[state.model] && state.available.gemini) document.querySelector('[data-model="gemini"]').click();
    $("live-status").textContent = state.live ? "Shared demo allowance: " + options.daily_attempt_limit + " model attempts / rolling day." : "Live calls are paused. All saved examples work without API calls.";
    for (const example of options.examples) {
      const b = document.createElement("button"); b.type = "button"; b.className = "example"; b.setAttribute("aria-pressed", "false");
      const image = document.createElement("img"); image.src = "/examples/" + example.id + "/original.png"; image.alt = "";
      const info = document.createElement("span"); const strong = document.createElement("strong"); strong.textContent = example.title;
      const small = document.createElement("small"); small.textContent = example.description; info.append(strong, small); b.append(image, info);
      b.addEventListener("click", () => run(async () => {
        const result = await api("/api/examples/" + example.id);
        const response = await fetch("/examples/" + example.id + "/original.png");
        if (!response.ok) throw new Error("The example image could not be loaded.");
        const blob = await response.blob();
        state.image = await new Promise((resolve, reject) => { const r = new FileReader(); r.onload = () => resolve(String(r.result).split(",")[1]); r.onerror = reject; r.readAsDataURL(blob); });
        state.mime = "image/png";
        if (state.imageURL) URL.revokeObjectURL(state.imageURL);
        state.imageURL = URL.createObjectURL(blob); $("uploaded-image").src = state.imageURL;
        $("file-name").textContent = example.title; $("upload-preview").hidden = false; $("dropzone").hidden = true; $("upload").value = "";
        showResult(result); tab("graph");
        document.querySelectorAll(".example").forEach(other => other.setAttribute("aria-pressed", String(other === b)));
        notice("Saved example opened. Zero model calls used. Its recorded model is shown above; your model choice applies to the next live run.");
      }, "Opening the saved example…"));
      $("examples").append(b);
    }
    controls();
  } catch { notice("The demo could not load. Refresh to try again.", true); }
}
initialize();
