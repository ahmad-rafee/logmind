"use strict";

(() => {
  const state = { imported: [], selected: null, collectionVersion: 0, selectionVersion: 0, loaded: false };
  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const message = (text, error = false) => {
    show("browser-notice", text);
    byId("browser-notice").classList.toggle("error", error);
  };

  async function requestJSON(path, options = {}) {
    const response = await fetch(path, { cache: "no-store", ...options });
    const result = await response.json();
    if (!response.ok) {
      const detail = typeof result.detail === "string" ? result.detail : JSON.stringify(result.detail);
      throw new Error(detail || `Request failed (${response.status}).`);
    }
    return result;
  }

  function clearSelection() {
    state.selectionVersion += 1;
    state.selected = null;
    window.dispatchEvent(new CustomEvent("logmind:input", { detail: null }));
    byId("incident-detail").hidden = true;
    byId("evidence-empty").hidden = false;
    show("evidence-empty", "Select an incident to inspect its observations.");
    byId("gold-view").open = false;
    byId("raw-input").open = false;
    byId("gold-content").replaceChildren();
    byId("observation-groups").replaceChildren();
    show("raw-input-text", "");
    for (const button of byId("incident-list").querySelectorAll("button")) {
      button.classList.remove("selected");
      button.setAttribute("aria-pressed", "false");
    }
  }

  function options(id, values, label) {
    const select = byId(id);
    const current = select.value;
    select.replaceChildren(new Option(label, ""), ...values.map(value => new Option(value, value)));
    if (values.includes(current)) select.value = current;
  }

  function renderList(items) {
    const list = byId("incident-list");
    list.replaceChildren();
    byId("list-empty").hidden = items.length > 0;
    show("list-empty", "No incidents match this collection and its filters.");
    for (const context of items) {
      const button = element("button", "incident-card");
      button.type = "button";
      button.setAttribute("aria-pressed", "false");
      button.append(element("strong", "", context.scenario_id || context.id));
      button.append(element("span", "case-id", context.id));
      button.append(element("span", "case-meta", `${context.variant_tags.join(" · ") || "supplied"} · ${context.observation_count} observations`));
      button.addEventListener("click", () => selectIncident(context, button));
      const row = element("li");
      row.append(button);
      list.append(row);
    }
  }

  async function loadCollection() {
    state.loaded = true;
    const version = ++state.collectionVersion;
    clearSelection();
    const supplied = byId("incident-source").value === "import";
    for (const id of ["split-field", "scenario-field", "variant-field", "evaluation-filters"]) byId(id).hidden = supplied;
    byId("test-notice").hidden = supplied || byId("incident-split").value !== "test";
    show("result-count", "LOADING");
    byId("incident-list").replaceChildren();
    byId("list-empty").hidden = false;
    show("list-empty", "Loading incidents…");
    message("Loading the incident collection…");
    try {
      if (supplied) {
        byId("import-panel").open = true;
        renderList(state.imported.map(item => item.context));
        show("result-count", `${state.imported.length} CASES`);
        message(state.imported.length ? "Validated supplied incidents. Nothing has been written to the frozen dataset." : "Import a JSON/JSONL file or paste data to create a supplied collection.");
        return;
      }
      const query = new URLSearchParams({ split: byId("incident-split").value });
      for (const [field, id] of [["scenario", "incident-scenario"], ["category", "incident-category"], ["variant", "incident-variant"]]) {
        if (byId(id).value) query.set(field, byId(id).value);
      }
      const result = await requestJSON(`/api/incidents?${query}`);
      if (version !== state.collectionVersion) return;
      options("incident-scenario", result.facets.scenarios, "All scenarios");
      options("incident-variant", result.facets.variants, "All variants");
      options("incident-category", result.evaluation_facets.categories, "All categories");
      renderList(result.items);
      show("result-count", `${result.items.length} / ${result.total} CASES`);
      message(`Frozen ${result.split} collection verified. Select an incident to inspect its evidence.`);
    } catch (error) {
      if (version !== state.collectionVersion) return;
      renderList([]);
      show("result-count", "UNAVAILABLE");
      message(error.message, true);
    }
  }

  function observations(input) {
    const groups = byId("observation-groups");
    groups.replaceChildren();
    const kinds = [["status", "Status"], ["termination", "Termination"], ["event", "Events"], ["log", "Logs"], ["metadata", "Metadata"]];
    for (const [kind, title] of kinds) {
      const items = input.observations.filter(item => item.kind === kind);
      const section = element("section", "observation-group");
      section.append(element("h3", "", `${title} · ${items.length}`));
      if (!items.length) section.append(element("p", "fine-print", "No observations of this kind supplied."));
      for (const observation of items) {
        const article = element("article", "observation");
        article.id = `observation-${input.observations.indexOf(observation)}`;
        article.dataset.observationId = observation.id;
        article.tabIndex = -1;
        article.append(element("h4", "", observation.id));
        const context = element("div", "observation-context");
        for (const key of ["namespace", "pod", "container", "container_name", "attempt", "restart_count", "pull_attempt", "timestamp", "captured_at"]) {
          if (observation.details[key] !== undefined) context.append(element("span", "context-chip", `${key}: ${JSON.stringify(observation.details[key])}`));
        }
        article.append(context, element("pre", "observation-text", observation.text));
        const details = element("details", "observation-details");
        details.append(element("summary", "", "Structured details"), element("pre", "", JSON.stringify(observation.details, null, 2)));
        article.append(details);
        section.append(article);
      }
      groups.append(section);
    }
  }

  async function selectIncident(context, button) {
    clearSelection();
    const version = state.selectionVersion;
    state.selected = { context, supplied: byId("incident-source").value === "import", evaluation: undefined };
    const selected = state.selected;
    button.classList.add("selected");
    button.setAttribute("aria-pressed", "true");
    show("evidence-empty", "Loading observations…");
    try {
      const result = selected.supplied
        ? state.imported.find(item => item.context.id === context.id)
        : await requestJSON(`/api/incidents/${encodeURIComponent(context.id)}?split=${encodeURIComponent(context.split)}`);
      if (version !== state.selectionVersion) return;
      selected.evaluation = selected.supplied ? result.evaluation : undefined;
      show("selected-id", context.id);
      show("selected-context", [context.scenario_id, context.split, context.source, ...context.variant_tags].filter(Boolean).join(" · "));
      observations(result.input);
      show("raw-input-text", JSON.stringify(result.input, null, 2));
      byId("gold-view").hidden = selected.supplied && !result.evaluation;
      byId("no-gold").hidden = !byId("gold-view").hidden;
      byId("incident-detail").hidden = false;
      byId("evidence-empty").hidden = true;
      window.dispatchEvent(new CustomEvent("logmind:input", { detail: result.input }));
    } catch (error) {
      if (version !== state.selectionVersion) return;
      show("evidence-empty", `Unable to load evidence: ${error.message}`);
      state.selected = null;
    }
  }

  byId("gold-view").addEventListener("toggle", async () => {
    const selected = state.selected;
    if (!byId("gold-view").open || !selected) return;
    const content = byId("gold-content");
    content.replaceChildren(element("p", "fine-print", "Loading evaluation labels…"));
    try {
      const evaluation = selected.evaluation === undefined
        ? (await requestJSON(`/api/incidents/${encodeURIComponent(selected.context.id)}/gold?split=${encodeURIComponent(selected.context.split)}`)).evaluation
        : selected.evaluation;
      if (state.selected !== selected) return;
      content.replaceChildren();
      if (!evaluation) return;
      content.append(element("h3", "", evaluation.category), element("p", "", evaluation.root_cause));
      content.append(element("h4", "", "Supporting excerpts"));
      for (const evidence of evaluation.evidence) content.append(element("pre", "", `${evidence.observation_id}: ${evidence.excerpt}`));
      content.append(element("h4", "", "Expected checks"));
      const checks = element("ul");
      for (const check of evaluation.expected_actions) checks.append(element("li", "", check));
      content.append(checks);
    } catch (error) {
      if (state.selected === selected) content.replaceChildren(element("p", "import-errors", error.message));
    }
  });

  async function importData(file) {
    byId("import-errors").hidden = true;
    const body = file ? byId("import-file").files[0] : byId("import-text").value;
    try {
      if (!body) throw new Error(file ? "Choose a JSON/JSONL file first." : "Paste JSON or JSONL first.");
      if ((file ? body.size : new TextEncoder().encode(body).length) > 1024 * 1024) throw new Error("Import exceeds the 1 MiB limit.");
      byId("validate-file").disabled = true;
      byId("validate-paste").disabled = true;
      const result = await requestJSON(`/api/import/validate?contract=${encodeURIComponent(byId("import-contract").value)}`, {
        method: "POST", headers: { "Content-Type": "text/plain; charset=utf-8" }, body,
      });
      state.imported = result.items;
      byId("incident-source").value = "import";
      await loadCollection();
    } catch (error) {
      show("import-errors", `Import rejected. Previous collection unchanged.\n${error.message}`);
      byId("import-errors").hidden = false;
    } finally {
      byId("validate-file").disabled = false;
      byId("validate-paste").disabled = false;
    }
  }

  function navigate() {
    const target = ["incidents", "comparison", "review"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "overview";
    for (const view of ["overview", "incidents", "comparison", "review"]) byId(`${view}-view`).hidden = view !== target;
    show("breadcrumb", `/ ${{overview: "Overview", incidents: "Incidents", comparison: "Compare", review: "Review"}[target]}`);
    for (const view of ["overview", "incidents", "comparison", "review"]) {
      const id = `${view}-nav`, active = view === target;
      byId(id).classList.toggle("active", active);
      if (active) byId(id).setAttribute("aria-current", "page");
      else byId(id).removeAttribute("aria-current");
    }
    if (target === "incidents" && !state.loaded) loadCollection();
  }

  window.addEventListener("logmind:run-input", event => {
    clearSelection();
    const input = event.detail;
    show("selected-id", input.incident_id);
    show("selected-context", input.incident_id.startsWith("live-") ? "Live cluster snapshot · evidence only · unscored" : "Saved interactive run · evidence-only snapshot");
    observations(input);
    show("raw-input-text", JSON.stringify(input, null, 2));
    byId("gold-view").hidden = true;
    byId("no-gold").hidden = false;
    byId("incident-detail").hidden = false;
    byId("evidence-empty").hidden = true;
    window.dispatchEvent(new CustomEvent("logmind:input", { detail: input }));
  });

  byId("incident-source").addEventListener("change", loadCollection);
  byId("incident-split").addEventListener("change", () => {
    for (const id of ["incident-scenario", "incident-variant", "incident-category"]) byId(id).value = "";
    loadCollection();
  });
  for (const id of ["incident-scenario", "incident-variant", "incident-category"]) byId(id).addEventListener("change", loadCollection);
  byId("evaluation-filters").addEventListener("toggle", () => {
    if (!byId("evaluation-filters").open && byId("incident-category").value) {
      byId("incident-category").value = "";
      loadCollection();
    }
  });
  byId("validate-file").addEventListener("click", () => importData(true));
  byId("validate-paste").addEventListener("click", () => importData(false));
  window.addEventListener("hashchange", navigate);
  navigate();
})();
