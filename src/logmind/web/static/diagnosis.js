"use strict";

(() => {
  let selected = null, viewed = null, active = null, submitting = false, refreshing = false, historySignature = "", statusError = false;
  const terminal = new Set(["completed", "failed", "cancelled", "interrupted"]);
  const node = (tag, text, className = "") => {
    const result = document.createElement(tag);
    result.textContent = text;
    result.className = className;
    return result;
  };
  const message = (text, error = false) => {
    show("diagnosis-status", text);
    byId("diagnosis-status").classList.toggle("error", error);
  };
  async function api(path, options = {}) {
    const response = await fetch(`/api/diagnosis/${path}`, { cache: "no-store", ...options });
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : JSON.stringify(result.detail));
    return result;
  }
  function controls() {
    byId("diagnosis-run").disabled = !selected || Boolean(active) || submitting;
    byId("diagnosis-cancel").hidden = !active;
    byId("diagnosis-cancel").disabled = !active || submitting;
  }
  function inputForJob() {
    if (!viewed) return null;
    return viewed.inputs.find(input => input.incident_id === byId("diagnosis-record").value) || viewed.inputs[0];
  }
  function matchingInput(input) {
    return input && selected && JSON.stringify(input) === JSON.stringify(selected);
  }
  function openInput() {
    const input = inputForJob();
    if (input) window.dispatchEvent(new CustomEvent("logmind:run-input", { detail: input }));
    render();
  }
  function render() {
    if (!viewed) return;
    const input = inputForJob();
    const record = viewed.records.find(item => item.incident_id === input?.incident_id);
    byId("diagnosis-result").hidden = !matchingInput(input);
    byId("diagnosis-open").hidden = matchingInput(input);
    message(`${viewed.backend} · ${viewed.status} · ${viewed.completed}/${viewed.requested} records · ${viewed.elapsed_seconds.toFixed(1)}s elapsed${viewed.error ? ` · ${viewed.error}` : ""}`, ["failed", "interrupted"].includes(viewed.status));
    byId("diagnosis-cancel").disabled = !active || submitting || (viewed.id === active && !viewed.cancellable);
    const exports = byId("diagnosis-exports");
    exports.replaceChildren();
    for (const name of viewed.exports) {
      const link = node("a", name === "records.jsonl" ? "Authoritative records.jsonl" : name === "predictions-valid-only.jsonl" ? "Predictions · JSON/schema valid, unscreened" : name);
      link.href = `/api/diagnosis/jobs/${viewed.id}/export/${encodeURIComponent(name)}`;
      link.download = name;
      exports.append(link);
    }
    if (!matchingInput(input)) return;
    const answer = byId("diagnosis-answer");
    answer.replaceChildren();
    const assessmentPanel = byId("diagnosis-assessment");
    assessmentPanel.replaceChildren();
    assessmentPanel.hidden = true;
    let outcome = viewed.status === "failed" ? "Run failed before a response was completed." : "No output record available.";
    if (record) {
      const telemetry = viewed.telemetry.find(item => item.incident_id === record.incident_id);
      const invalid = record.parse_errors.length || record.schema_errors.length || record.reference_errors.length;
      outcome = telemetry?.inference_error ? "Inference failure · raw record retained" : invalid ? "Invalid output · not a valid prediction" : record.prediction.category === "insufficient_evidence" ? "Abstention · insufficient evidence" : "Valid structured prediction · factual support has not been reviewed";
      const assessment = viewed.evidence_assessments?.find(item => item.incident_id === record.incident_id);
      const unsupported = !invalid && assessment?.status === "unsupported";
      if (!invalid && assessment) {
        if (unsupported) outcome = "Diagnosis not supported · application evidence check";
        else if (assessment.status === "minimum_evidence_present") outcome = "Minimum category evidence present · full factual support remains unreviewed";
        assessmentPanel.hidden = false;
        assessmentPanel.append(node("strong", unsupported ? "Application decision: abstain from accepting this diagnosis." : "Application evidence check"));
        for (const reason of assessment.reasons) assessmentPanel.append(node("p", reason));
        assessmentPanel.append(node("p", `Current application check · ${assessment.version}. The model output below is preserved unchanged.`));
        const details = node("details", "");
        details.append(node("summary", "Evidence-check provenance"), node("pre", JSON.stringify(assessment, null, 2)));
        assessmentPanel.append(details);
      }
      if (record.prediction) {
        const prediction = record.prediction;
        answer.append(node("h3", `Model proposal: ${prediction.category}${unsupported ? " · not accepted" : ""}`), node("p", prediction.root_cause), node("p", `Model uncertainty: ${prediction.uncertain ? "yes" : "no"}`), node("p", prediction.explanation));
        const bounds = record.run.environment.structured_bounds;
        if (bounds && ["root_cause", "explanation"].some(field =>
          Array.from(prediction[field]).length >= bounds[field])) {
          answer.append(node("p", "Generation note: a text field reached its configured character bound; its ending may be incomplete. The original model response is retained.", "fine-print"));
        }
        answer.append(node("h4", "Evidence citations"));
        const citations = node("div", "", "evidence-citations");
        for (const id of prediction.evidence_ids) {
          const observation = Array.from(document.querySelectorAll(".observation")).find(item => item.dataset.observationId === id);
          if (!observation) citations.append(node("span", `${id} · nonexistent reference`, "missing-citation"));
          else {
            const link = node("a", id);
            link.href = `#${observation.id}`;
            link.addEventListener("click", event => {
              event.preventDefault();
              observation.scrollIntoView({ block: "center" });
              observation.focus({ preventScroll: true });
              observation.classList.add("cited-observation");
              setTimeout(() => observation.classList.remove("cited-observation"), 2500);
            });
            citations.append(link);
          }
        }
        if (!prediction.evidence_ids.length) citations.append(node("span", "No evidence IDs supplied."));
        answer.append(citations, node("h4", "Model-suggested checks · not executed"));
        const checks = node("ul", "");
        for (const check of prediction.recommended_checks) checks.append(node("li", check));
        answer.append(checks);
      }
      const validationNotes = [];
      if (record.parse_errors.length) validationNotes.push("The model response is not valid JSON. No prediction was accepted; the original response is preserved below.");
      else if (record.schema_errors.length) validationNotes.push("The model returned JSON that does not match the prediction contract. No prediction was accepted.");
      else if (record.reference_errors.length) validationNotes.push("The prediction has invalid incident or evidence references. Verify the citations against the selected input.");
      const outputLimit = record.run.decoding_settings.max_new_tokens;
      if (invalid && outputLimit && telemetry?.output_tokens >= outputLimit) validationNotes.push(`Generation reached its ${outputLimit}-token output limit. The response may be cut off; inspect the raw response. A larger limit alone does not ensure valid JSON or a supported diagnosis.`);
      show("diagnosis-errors-note", validationNotes.join(" "));
      show("diagnosis-raw", record.raw_response);
      show("diagnosis-errors-text", JSON.stringify({ parse_errors: record.parse_errors, schema_errors: record.schema_errors, reference_errors: record.reference_errors }, null, 2));
      show("diagnosis-telemetry", JSON.stringify({ job_wall_seconds: viewed.elapsed_seconds, model_load_seconds: viewed.progress.model_load_seconds ?? "Unavailable (no model loaded)", inference_seconds: record.elapsed_seconds, measurement: telemetry || "Unavailable" }, (key, value) => value === null ? (key === "inference_error" ? "None" : "Unavailable / not measured") : value, 2));
      show("diagnosis-provenance", JSON.stringify(record.run, null, 2));
      byId("diagnosis-errors").open = Boolean(invalid);
    } else {
      show("diagnosis-raw", "Unavailable: no response was completed.");
      show("diagnosis-errors-note", "");
      show("diagnosis-errors-text", viewed.error || "No record validation errors available yet.");
      show("diagnosis-telemetry", JSON.stringify({ job_wall_seconds: viewed.elapsed_seconds, model_load_seconds: viewed.progress.model_load_seconds ?? null, measurement: "Unavailable: no record completed" }, null, 2));
      show("diagnosis-provenance", "No record manifest yet. Saved inputs, job metadata, and any captured config/source files remain in the run directory.");
    }
    if (input?.incident_id.startsWith("live-")) outcome += " · Live showcase: unscored; verify every claim against the captured status.";
    show("diagnosis-outcome", outcome);
    byId("diagnosis-outcome").classList.toggle("invalid-outcome", outcome.startsWith("Diagnosis not supported") || outcome.startsWith("Invalid") || outcome.startsWith("Inference failure") || viewed.status === "failed");
  }
  function setViewed(job, reveal = false) {
    const oldId = byId("diagnosis-record").value;
    if (viewed?.id !== job.id) byId("diagnosis-backend").value = ["lora", "lora-json"].includes(job.backend) ? "lora-v2-json" : job.backend;
    viewed = job;
    const select = byId("diagnosis-record");
    select.replaceChildren(...job.inputs.map(input => new Option(input.incident_id, input.incident_id)));
    if (job.inputs.some(input => input.incident_id === oldId)) select.value = oldId;
    byId("diagnosis-record-field").hidden = job.inputs.length === 1;
    byId("diagnosis-history").value = job.id;
    if (reveal) openInput();
    else render();
  }
  async function history() {
    const result = await api("jobs");
    const signature = JSON.stringify(result.items);
    if (signature === historySignature) return;
    historySignature = signature;
    const select = byId("diagnosis-history");
    const old = select.value || viewed?.id || "";
    select.replaceChildren(new Option("Choose a saved run", ""), ...result.items.map(job => new Option(`${job.backend} · ${job.status} · ${job.created_at} · ${job.id.slice(0, 8)}`, job.id)));
    select.value = old;
  }
  async function refresh() {
    if (refreshing) return;
    refreshing = true;
    try {
      const status = await api("status");
      active = status.active_id;
      show("model-availability", `Model: ${status.model.state} · ${status.model.message} | Trained LoRA: ${status.lora.state} · ${status.lora.message} | Abstention v2: ${status.lora_v2.state} · ${status.lora_v2.message}`);
      controls();
      if (!viewed && active && active !== "another-server") setViewed(await api(`jobs/${active}`));
      if (viewed && !terminal.has(viewed.status)) setViewed(await api(`jobs/${viewed.id}`));
      else if (statusError && viewed) render();
      else if (statusError) message("Ready to inspect saved runs or diagnose a selected incident.");
      await history();
      statusError = false;
    } catch (error) { statusError = true; message(`Workspace status unavailable: ${error.message}. Refresh runs to retry.`, true); }
    finally { refreshing = false; }
  }
  window.addEventListener("logmind:input", event => {
    selected = event.detail;
    show("diagnosis-selection", selected ? `Selected: ${selected.incident_id}` : "Select an incident below to run a diagnosis.");
    controls();
    if (viewed) render();
  });
  byId("diagnosis-run").addEventListener("click", async () => {
    if (!selected || active || submitting) return;
    submitting = true;
    controls();
    try {
      const job = await api("jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ backend: byId("diagnosis-backend").value, inputs: [selected] }) });
      active = terminal.has(job.status) ? null : job.id;
      setViewed(job);
      await history();
    } catch (error) { message(error.message, true); }
    finally { submitting = false; controls(); }
  });
  byId("diagnosis-cancel").addEventListener("click", async () => {
    if (!active) return;
    submitting = true;
    controls();
    try {
      const job = await api(`jobs/${active}/cancel`, { method: "POST" });
      if (viewed?.id === job.id) setViewed(job);
    } catch (error) { message(error.message, true); }
    finally { submitting = false; controls(); }
  });
  byId("diagnosis-history").addEventListener("change", async () => {
    if (!byId("diagnosis-history").value) return;
    try { setViewed(await api(`jobs/${byId("diagnosis-history").value}`), true); }
    catch (error) { message(error.message, true); }
  });
  byId("diagnosis-record").addEventListener("change", openInput);
  byId("diagnosis-open").addEventListener("click", openInput);
  byId("diagnosis-reload").addEventListener("click", refresh);
  refresh();
  setInterval(refresh, 1000);
})();
