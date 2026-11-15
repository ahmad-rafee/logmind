"use strict";
(() => {
  let pods = [], snapshot = null, busy = false, enabled = false;
  const controls = () => {
    for (const id of ["cluster-list", "cluster-capture", "cluster-namespace", "cluster-pod", "cluster-container", "cluster-logs"]) byId(id).disabled = busy || !enabled;
    byId("cluster-use").disabled = busy || !snapshot;
  };
  async function request(path, options = {}) {
    const response = await fetch(`/api/cluster/${path}`, {cache: "no-store", ...options});
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : JSON.stringify(result.detail));
    return result;
  }
  const clear = () => { snapshot = null; show("cluster-preview", ""); show("cluster-warnings", ""); controls(); };
  const containers = () => {
    byId("cluster-container").replaceChildren(...(pods.find(p => p.name === byId("cluster-pod").value)?.containers || []).map(name => new Option(name, name)));
    clear();
  };
  async function operation(callback) {
    clear(); busy = true; controls();
    try { await callback(); }
    catch (error) { show("cluster-warnings", error.message); }
    finally { busy = false; controls(); }
  }
  byId("cluster-list").addEventListener("click", () => operation(async () => {
    pods = []; byId("cluster-pod").replaceChildren(); containers();
    const result = await request(`pods?namespace=${encodeURIComponent(byId("cluster-namespace").value)}`);
    pods = result.items;
    byId("cluster-pod").replaceChildren(...pods.map(p => new Option(`${p.name} · ${p.phase}`, p.name)));
    containers();
    if (!pods.length) show("cluster-warnings", "No pods found in this namespace.");
  }));
  byId("cluster-capture").addEventListener("click", () => operation(async () => {
    const result = await request("snapshot", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({namespace: byId("cluster-namespace").value, pod: byId("cluster-pod").value, container: byId("cluster-container").value, include_logs: byId("cluster-logs").checked})});
    snapshot = result.input;
    show("cluster-preview", JSON.stringify(snapshot, null, 2));
    show("cluster-warnings", result.warnings.join(" "));
  }));
  byId("cluster-use").addEventListener("click", () => {
    if (snapshot) window.dispatchEvent(new CustomEvent("logmind:run-input", {detail: snapshot}));
  });
  byId("cluster-pod").addEventListener("change", containers);
  byId("cluster-namespace").addEventListener("input", () => { pods = []; byId("cluster-pod").replaceChildren(); containers(); });
  for (const id of ["cluster-container", "cluster-logs"]) byId(id).addEventListener("change", clear);
  controls();
  request("status").then(result => {
    enabled = result.enabled;
    show("cluster-status", enabled ? `Connected context: ${result.context}. Collection runs only on request.` : "Disabled. Start with --kubeconfig PATH --kube-context NAME to enable.");
    controls();
  }).catch(error => show("cluster-status", error.message));
})();
