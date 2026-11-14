"use strict";

(() => {
  let comparisonLoaded = false,
    reviewLoaded = false,
    caseVersion = 0;
  let worksheet = null,
    dirty = false,
    busy = false;
  const fields = {
    support_rating: "rating-support",
    unsupported_factual_claim: "rating-claim",
    recommendations_relevant: "rating-relevant",
    recommendations_safe: "rating-safe",
    reviewer: "rating-reviewer",
    reviewer_type: "rating-type",
    review_date: "rating-date",
    notes: "rating-notes",
  };
  const booleanFields = new Set([
    "unsupported_factual_claim",
    "recommendations_relevant",
    "recommendations_safe",
  ]);
  const el = (tag, text, className = "") => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    node.className = className;
    return node;
  };
  const pretty = (value) => JSON.stringify(value, null, 2);
  const pct = (value) =>
    value == null ? "Unavailable" : `${(value * 100).toFixed(1)}%`;
  const seconds = (value) =>
    value == null ? "Unavailable" : `${value.toFixed(6)} s`;
  const memory = (value) =>
    value == null ? "Unavailable" : `${(value / 1048576).toFixed(1)} MiB`;
  function notice(id, text, error = false) {
    show(id, text);
    byId(id).classList.toggle("error", error);
  }
  async function api(path, options = {}) {
    const response = await fetch(`/api/${path}`, {
      cache: "no-store",
      ...options,
    });
    const result = await response.json();
    if (!response.ok)
      throw new Error(
        typeof result.detail === "string"
          ? result.detail
          : pretty(result.detail),
      );
    return result;
  }
  const jsonRequest = (method, body) => ({
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  function table(headers, rows, label, confusion = false) {
    const wrap = el("div", undefined, "table-scroll");
    wrap.tabIndex = 0;
    wrap.setAttribute("role", "region");
    wrap.setAttribute("aria-label", label);
    const result = el(
      "table",
      undefined,
      `results-table${confusion ? " confusion-table" : ""}`,
    );
    const head = el("thead"),
      heading = el("tr");
    for (const title of headers) {
      const th = el("th", title);
      th.scope = "col";
      heading.append(th);
    }
    head.append(heading);
    const body = el("tbody");
    for (const values of rows) {
      const row = el("tr");
      values.forEach((value, index) => {
        const cell = el(index ? "td" : "th", String(value));
        if (!index) cell.scope = "row";
        row.append(cell);
      });
      body.append(row);
    }
    result.append(head, body);
    wrap.append(result);
    return wrap;
  }
  function disclosure(title, content) {
    const details = el("details");
    details.append(
      el("summary", title),
      el("pre", typeof content === "string" ? content : pretty(content)),
    );
    return details;
  }
  function evidence(input, prefix) {
    const section = el("div");
    section.append(el("h3", "Shared observations"));
    input.observations.forEach((observation, index) => {
      const article = el("article", undefined, "observation");
      article.id = `${prefix}-${index}`;
      article.tabIndex = -1;
      article.append(
        el("h4", `${observation.kind} · ${observation.id}`),
        el("pre", observation.text, "observation-text"),
        disclosure("Structured details", observation.details),
      );
      section.append(article);
    });
    return section;
  }
  function recordCard(
    title,
    record,
    input,
    prefix,
    review = null,
    showReviewStatus = true,
  ) {
    const card = el("article", undefined, "prediction-card");
    const invalid =
      !record.prediction ||
      record.parse_errors.length ||
      record.schema_errors.length ||
      record.reference_errors.length;
    card.append(
      el("h3", title),
      el(
        "p",
        invalid
          ? "Invalid output · retained in full-N results"
          : record.prediction.category === "insufficient_evidence"
            ? "Valid abstention"
            : "Valid structured output · classification correctness is separate",
        "notice",
      ),
    );
    if (record.prediction) {
      const prediction = record.prediction;
      card.append(
        el("h4", prediction.category),
        el("p", prediction.root_cause),
        el("p", `Uncertain: ${prediction.uncertain ? "yes" : "no"}`),
        el("p", prediction.explanation),
      );
      const citations = el("div", undefined, "evidence-citations");
      for (const id of prediction.evidence_ids) {
        const index = input.observations.findIndex(
          (observation) => observation.id === id,
        );
        if (index < 0)
          citations.append(
            el("span", `${id} · nonexistent reference`, "missing-citation"),
          );
        else {
          const target = `${prefix}-${index}`,
            link = el("a", id);
          link.href = `#${target}`;
          link.addEventListener("click", (event) => {
            event.preventDefault();
            const observation = byId(target);
            for (
              let ancestor = observation.parentElement;
              ancestor;
              ancestor = ancestor.parentElement
            )
              if (ancestor.tagName === "DETAILS") ancestor.open = true;
            observation.scrollIntoView({ block: "center" });
            observation.focus({ preventScroll: true });
            observation.classList.add("cited-observation");
            setTimeout(
              () => observation.classList.remove("cited-observation"),
              2500,
            );
          });
          citations.append(link);
        }
      }
      card.append(
        el("h4", "Evidence citations"),
        citations,
        el("h4", "Recommended checks · read only"),
      );
      const checks = el("ul");
      for (const check of prediction.recommended_checks)
        checks.append(el("li", check));
      card.append(checks);
    }
    card.append(
      disclosure("Raw response and validation errors", {
        raw_response: record.raw_response,
        parse_errors: record.parse_errors,
        schema_errors: record.schema_errors,
        reference_errors: record.reference_errors,
      }),
    );
    if (record.run)
      card.append(disclosure("Original run provenance", record.run));
    if (review) {
      card.append(
        el(
          "p",
          `Completed ${review.reviewer_type} review by ${review.reviewer} (${review.review_date}): ${review.support_rating}. Unsupported factual claim: ${review.unsupported_factual_claim ? "yes" : "no"}.`,
        ),
      );
      card.append(
        el("p", review.notes),
        disclosure(
          "Automatic flags · not factual review",
          review.automatic_flags,
        ),
      );
    } else if (showReviewStatus)
      card.append(
        el(
          "p",
          "No completed per-case review attached here. Automatic flags alone do not establish factual support.",
        ),
      );
    return card;
  }
  function renderOverview(result) {
    const backends = ["rules", "model"],
      metrics = result.metrics;
    const rows = [
      [
        "Full denominator",
        ...backends.map(
          (b) =>
            `${metrics[b].n} incidents / ${metrics[b].scenarios} scenarios`,
        ),
      ],
      [
        "Accuracy",
        ...backends.map(
          (b) =>
            `${metrics[b].correct}/${metrics[b].n} (${pct(metrics[b].accuracy)})`,
        ),
      ],
      [
        "Macro-F1 · six failure classes",
        ...backends.map((b) => metrics[b].macro_f1_six_classes.toFixed(4)),
      ],
      [
        "Valid output",
        ...backends.map(
          (b) =>
            `${metrics[b].valid_outputs}/${metrics[b].n} (${pct(metrics[b].valid_output_rate)})`,
        ),
      ],
      [
        "Abstentions",
        ...backends.map((b) => `${metrics[b].abstentions}/${metrics[b].n}`),
      ],
      [
        "Correct abstention rate",
        ...backends.map((b) => pct(metrics[b].correct_abstention_rate)),
      ],
      ["Missing outputs", ...backends.map((b) => metrics[b].missing_outputs)],
      [
        "Automatically flagged predictions",
        ...backends.map((b) => metrics[b].automatic_flagged_predictions),
      ],
      [
        "Unsupported claims · completed agent sample",
        ...backends.map(
          (b) =>
            `${result.reviews[b].unsupported_factual_claims}/${result.reviews[b].reviewed_predictions} (${pct(result.reviews[b].reviewed_hallucination_rate)})`,
        ),
      ],
    ];
    byId("quality-table").replaceChildren(
      table(
        ["Measure", "CPU rules", "Qwen3-1.7B"],
        rows,
        "Full-N quality results",
      ),
    );
    show(
      "comparison-review-method",
      `${result.review_method} ${result.reviews.model.limitations}`,
    );
    show(
      "comparison-metrics-raw",
      pretty({ evaluator: metrics, completed_reviews: result.reviews }),
    );
    const matrices = byId("comparison-matrices");
    matrices.replaceChildren();
    for (const backend of backends) {
      const m = metrics[backend];
      matrices.append(
        el("h3", backend),
        table(
          ["Class", "Support", "Precision", "Recall", "F1"],
          Object.entries(m.per_class).map(([name, row]) => [
            name,
            row.support,
            row.precision.toFixed(4),
            row.recall.toFixed(4),
            row.f1.toFixed(4),
          ]),
          `${backend} class supports`,
        ),
      );
      const columns = Object.keys(Object.values(m.confusion_matrix)[0]);
      matrices.append(
        table(
          ["Gold ↓ / predicted →", ...columns],
          Object.entries(m.confusion_matrix).map(([name, row]) => [
            name,
            ...columns.map((column) => row[column]),
          ]),
          `${backend} confusion matrix`,
          true,
        ),
      );
    }
    const benchmark = result.benchmark;
    show(
      "benchmark-scope",
      `${benchmark.incident_ids.length} fixed held-out inputs · ${benchmark.repetitions} repetitions per mode · short/non-long subset; full-test quality above has N=50.`,
    );
    const measurements = [];
    for (const backend of backends)
      for (const mode of ["cold", "warm"]) {
        const row = benchmark.backends[backend][mode];
        measurements.push([
          `${backend} · ${mode}`,
          row.n_measurements,
          seconds(row.median_seconds),
          seconds(row.p95_seconds),
          memory(row.peak_rss_bytes),
          memory(row.gpu_peak_allocated_bytes),
          row.input_tokens
            ? `${row.input_tokens.min}–${row.input_tokens.max}`
            : "N/A · rules",
          row.output_tokens
            ? `${row.output_tokens.min}–${row.output_tokens.max}`
            : "N/A · rules",
        ]);
      }
    byId("benchmark-table").replaceChildren(
      table(
        [
          "Backend / mode",
          "N",
          "Median",
          "p95",
          "Peak RSS",
          "Peak GPU allocated",
          "Input tokens",
          "Output tokens",
        ],
        measurements,
        "Cold and warm benchmark results",
      ),
    );
    show(
      "benchmark-details",
      pretty({
        policy: benchmark.policy,
        measurements: benchmark.backends,
        hardware: result.hardware,
      }),
    );
    show("comparison-integrity", pretty(result.integrity));
    const reports = byId("comparison-reports");
    reports.replaceChildren();
    for (const name of result.reports) {
      const link = el("a", name);
      link.href = `/api/comparison/reports/${name}`;
      link.download = name;
      reports.append(link);
    }
  }
  async function loadComparison() {
    byId("comparison-refresh").disabled = true;
    byId("comparison-content").hidden = true;
    caseVersion += 1;
    byId("comparison-pair").replaceChildren();
    byId("comparison-evidence").replaceChildren();
    byId("comparison-gold").hidden = true;
    show(
      "comparison-case-notice",
      "Choose a held-out incident to compare matching outputs.",
    );
    notice(
      "comparison-notice",
      "Verifying frozen data, the pinned archive index, and every archived file…",
    );
    try {
      const [result, cases] = await Promise.all([
        api("comparison/phase0"),
        api("comparison/incidents"),
      ]);
      renderOverview(result);
      byId("comparison-case").replaceChildren(
        new Option("Choose an incident", ""),
        ...cases.items.map(
          (item) =>
            new Option(
              `${item.scenario_id} · ${item.variant_tags.join(", ")} · ${item.id}`,
              item.id,
            ),
        ),
      );
      byId("comparison-content").hidden = false;
      comparisonLoaded = true;
      notice(
        "comparison-notice",
        `Published snapshot verified at ${result.integrity.verified_at} · ${result.integrity.files} archive files · frozen dataset v1.`,
      );
    } catch (error) {
      notice("comparison-notice", error.message, true);
      comparisonLoaded = false;
    } finally {
      byId("comparison-refresh").disabled = false;
    }
  }
  byId("comparison-case").addEventListener("change", async () => {
    const id = byId("comparison-case").value,
      version = ++caseVersion;
    byId("comparison-pair").replaceChildren();
    byId("comparison-evidence").replaceChildren();
    byId("comparison-gold").hidden = true;
    if (!id) {
      show(
        "comparison-case-notice",
        "Choose a held-out incident to compare matching outputs.",
      );
      return;
    }
    show("comparison-case-notice", "Verifying and loading matching outputs…");
    try {
      const result = await api(
        `comparison/incidents/${encodeURIComponent(id)}`,
      );
      if (version !== caseVersion) return;
      byId("comparison-evidence").append(
        evidence(result.input, "compare-evidence"),
      );
      byId("comparison-pair").append(
        ...["rules", "model"].map((backend) =>
          recordCard(
            backend,
            result.records[backend],
            result.input,
            "compare-evidence",
            result.reviews[backend],
          ),
        ),
      );
      show("comparison-gold-text", pretty(result.gold));
      byId("comparison-gold").hidden = false;
      show(
        "comparison-case-notice",
        `${result.context.scenario_id} · ${result.context.id} · shared observations; gold labels are in the disclosure below.`,
      );
    } catch (error) {
      if (version === caseVersion)
        show("comparison-case-notice", error.message);
    }
  });
  function reviewControls() {
    for (const id of Object.values(fields)) byId(id).disabled = busy;
    byId("review-backend").disabled = busy;
    byId("review-seed").disabled = busy;
    for (const id of [
      "review-history",
      "review-case",
      "review-create",
      "review-refresh",
    ])
      byId(id).disabled = dirty || busy;
    byId("review-save").disabled = !worksheet || !dirty || busy;
    byId("review-discard").disabled = !worksheet || busy;
    byId("review-validate").disabled = !worksheet || dirty || busy;
  }
  function selectedRow() {
    return worksheet?.rows.find(
      (row) => row.incident_id === byId("review-case").value,
    );
  }
  function exportLinks(target, id) {
    const links = byId(target);
    links.replaceChildren();
    if (!id || !worksheet) return;
    for (const name of [
      "completed.jsonl",
      "summary.json",
      "sample.jsonl",
      "provenance.json",
    ]) {
      const link = el("a", name);
      link.href = `/api/reviews/${worksheet.id}/exports/${id}/${name}`;
      link.download = name;
      links.append(link);
    }
  }
  function renderReviewRow() {
    const row = selectedRow();
    if (!row) return;
    const facts = byId("review-facts");
    facts.replaceChildren();
    facts.append(
      el(
        "p",
        `Gold category: ${row.gold_category} · original output valid: ${row.valid ? "yes" : "no"}. Original observations, raw output, errors, flags, and sample membership are read only.`,
      ),
    );
    const input = {
      incident_id: row.incident_id,
      observations: row.observations,
    };
    const observations = el("details"),
      original = evidence(input, "review-evidence");
    original.classList.add("review-observations");
    original.tabIndex = 0;
    original.setAttribute("role", "region");
    original.setAttribute("aria-label", "Original review observations");
    observations.append(el("summary", "Original observations"), original);
    observations.open = true;
    facts.append(
      observations,
      recordCard(
        "Preregistered response",
        row,
        input,
        "review-evidence",
        null,
        false,
      ),
      disclosure("Automatic flags · review aids only", row.automatic_flags),
    );
    for (const [field, id] of Object.entries(fields))
      byId(id).value = row[field] == null ? "" : String(row[field]);
    dirty = false;
    reviewControls();
  }
  function setWorksheet(result, rowId = null) {
    worksheet = result;
    byId("review-editor").hidden = false;
    const old = rowId || byId("review-case").value;
    byId("review-case").replaceChildren(
      ...result.rows.map(
        (row, index) =>
          new Option(
            `${index + 1}. ${row.gold_category} · ${row.incident_id}`,
            row.incident_id,
          ),
      ),
    );
    if (result.rows.some((row) => row.incident_id === old))
      byId("review-case").value = old;
    byId("review-history").value = result.id;
    show(
      "review-progress",
      `${result.backend} worksheet · revision ${result.revision} · ${result.completed_rows}/${result.required_rows} complete rows · ${result.summary ? "Full sample validated" : "Reviewed rate unavailable until complete-sample validation"}`,
    );
    const summary = byId("review-summary");
    summary.replaceChildren();
    if (result.summary)
      summary.append(
        el(
          "p",
          `Unsupported factual claims: ${result.summary.unsupported_factual_claims}/${result.summary.reviewed_predictions} (${pct(result.summary.reviewed_hallucination_rate)}). Declared reviewer types: ${result.summary.reviewer_types.join(", ")}.`,
        ),
        el("p", result.summary.limitations),
        disclosure("Validated summary", result.summary),
      );
    else
      summary.append(
        el(
          "p",
          "No validated reviewed rate. Unanswered or incomplete reviews must not be interpreted as zero hallucinations.",
        ),
      );
    exportLinks("review-exports", result.validated_export);
    const previous = byId("review-previous-exports");
    previous.replaceChildren();
    for (const id of result.snapshots) {
      const link = el("a", `Snapshot ${id.slice(0, 8)} · completed.jsonl`);
      link.href = `/api/reviews/${result.id}/exports/${id}/completed.jsonl`;
      link.download = "completed.jsonl";
      previous.append(link);
    }
    renderReviewRow();
  }
  async function reviewHistory() {
    const result = await api("reviews");
    const selected = worksheet?.id || byId("review-history").value;
    byId("review-history").replaceChildren(
      new Option("Choose a worksheet", ""),
      ...result.items.map(
        (item) =>
          new Option(
            `${item.backend} · ${item.seed} · ${item.created_at} · ${item.id.slice(0, 8)}`,
            item.id,
          ),
      ),
    );
    byId("review-history").value = selected;
    reviewLoaded = true;
  }
  async function reviewAction(action) {
    if (busy) return;
    busy = true;
    reviewControls();
    notice(
      "review-notice",
      "Verifying baseline integrity and processing the worksheet…",
    );
    try {
      await action();
    } catch (error) {
      notice("review-notice", error.message, true);
    } finally {
      busy = false;
      reviewControls();
    }
  }
  byId("review-create").addEventListener("click", () =>
    reviewAction(async () => {
      const result = await api(
        "reviews",
        jsonRequest("POST", {
          backend: byId("review-backend").value,
          seed: byId("review-seed").value,
        }),
      );
      setWorksheet(result);
      await reviewHistory();
      notice(
        "review-notice",
        result.seed === "published_agent"
          ? "Copied published agent ratings with original attribution. Validate the full sample before exporting."
          : "Blank worksheet created. All ratings are unanswered; inspect each case before rating.",
      );
    }),
  );
  byId("review-history").addEventListener("change", () => {
    const id = byId("review-history").value;
    if (!id) return;
    reviewAction(async () => {
      setWorksheet(await api(`reviews/${id}`));
      notice(
        "review-notice",
        "Saved worksheet loaded against the verified, unchanged sample.",
      );
    });
  });
  byId("review-case").addEventListener("change", renderReviewRow);
  byId("review-form").addEventListener("input", () => {
    dirty = true;
    reviewControls();
    notice(
      "review-notice",
      "Unsaved row ratings. Save or discard before switching cases or validating.",
    );
  });
  byId("review-form").addEventListener("submit", (event) => {
    event.preventDefault();
    reviewAction(async () => {
      const ratings = {};
      for (const [field, id] of Object.entries(fields)) {
        const value = byId(id).value;
        ratings[field] =
          value === ""
            ? null
            : booleanFields.has(field)
              ? value === "true"
              : value;
      }
      setWorksheet(
        await api(
          `reviews/${worksheet.id}`,
          jsonRequest("PATCH", {
            revision: worksheet.revision,
            updates: [{ incident_id: selectedRow().incident_id, ratings }],
          }),
        ),
      );
      notice(
        "review-notice",
        "Ratings saved. Whole-sample validation is required for a reviewed rate and new export.",
      );
    });
  });
  byId("review-validate").addEventListener("click", () =>
    reviewAction(async () => {
      setWorksheet(
        await api(
          `reviews/${worksheet.id}/validate`,
          jsonRequest("POST", { revision: worksheet.revision }),
        ),
      );
      notice(
        "review-notice",
        "Complete sample validated with the existing review validator. New immutable export created.",
      );
    }),
  );
  byId("review-discard").addEventListener("click", () =>
    reviewAction(async () => {
      setWorksheet(await api(`reviews/${worksheet.id}`));
      notice(
        "review-notice",
        "Local edits discarded; latest saved worksheet loaded.",
      );
    }),
  );
  byId("review-refresh").addEventListener("click", () =>
    reviewAction(async () => {
      await reviewHistory();
      if (worksheet) setWorksheet(await api(`reviews/${worksheet.id}`));
      notice(
        "review-notice",
        "Worksheet list and selected revision refreshed.",
      );
    }),
  );
  byId("comparison-refresh").addEventListener("click", loadComparison);
  function navigate() {
    if (location.hash === "#comparison" && !comparisonLoaded) loadComparison();
    if (location.hash === "#review" && !reviewLoaded)
      reviewAction(async () => {
        await reviewHistory();
        notice(
          "review-notice",
          "Baseline integrity verified. Choose or create a worksheet.",
        );
      });
  }
  window.addEventListener("hashchange", navigate);
  navigate();
  reviewControls();
})();
