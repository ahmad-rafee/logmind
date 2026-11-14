"use strict";

const byId = (id) => document.getElementById(id);
const show = (id, value) => { byId(id).textContent = value; };

async function getJSON(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) throw new Error(`Request failed (${response.status}).`);
  return response.json();
}

async function refresh() {
  const button = byId("refresh");
  button.disabled = true;
  show("notice", "Checking the workspace and frozen dataset…");
  byId("notice").classList.remove("error");
  for (const id of ["incident-count", "scenario-count", "split-count"]) show(id, "—");
  for (const id of ["rules-status", "model-status", "dataset-badge"]) {
    show(id, "CHECKING");
    byId(id).className = "badge";
  }
  show("split-detail", "Awaiting verification");
  show("dataset-details", "Verification in progress.");
  try {
    const [status, dataset] = await Promise.all([getJSON("/api/status"), getJSON("/api/dataset")]);
    show("app-version", status.version);
    show("rules-status", "AVAILABLE");
    byId("rules-status").classList.add("success");
    show("model-status", status.model_runtime_installed ? "INSTALLED" : "NOT INSTALLED");
    show("runtime-detail", status.model_readiness);
    if (!dataset.verified) throw new Error(`Dataset unavailable: ${dataset.error}`);
    show("incident-count", dataset.counts.incidents);
    show("scenario-count", dataset.counts.scenarios);
    show("split-count", Object.keys(dataset.counts.splits).length);
    show("split-detail", Object.entries(dataset.counts.splits).map(([name, count]) => `${count} ${name}`).join(" · "));
    show("dataset-version", dataset.version);
    show("dataset-badge", "VERIFIED");
    byId("dataset-badge").classList.add("success");
    show("dataset-details", `Published manifest SHA-256: ${dataset.manifest_sha256}`);
    show("notice", "Workspace connected. Frozen data and reproduction artifacts verified.");
  } catch (error) {
    show("notice", error.message);
    byId("notice").classList.add("error");
    show("dataset-badge", "UNAVAILABLE");
    show("dataset-details", "No verified dataset counts are available. See the workspace message above.");
  } finally {
    button.disabled = false;
  }
}

byId("refresh").addEventListener("click", refresh);
refresh();
