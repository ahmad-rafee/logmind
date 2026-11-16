# Implementation roadmap

Checked items are complete; unchecked items remain open. Each completed item has an HTML comment recording its completion evidence, visible in the Markdown source.

## Phase 0: runnable baseline (complete)

### 1. Package and contracts

- [x] Create an installable Python package using a `src/` layout and Python 3.12.
  <!-- Completed 2026-11-12: pyproject.toml and src/logmind provide CLI/module entry points; wheel and source distribution builds verified. Included in commit ea90ed6. -->
- [x] Pin runtime and development dependencies.
  <!-- Completed 2026-11-12: uv.lock records exact dependency versions; locked setup verified. Included in commit ea90ed6. -->
- [x] Define strict incident, prompt-input, prediction, run-manifest, and prediction-record schemas.
  <!-- Completed 2026-11-12: src/logmind/schemas.py rejects extra fields and incorrect types, separates prompt-visible input, checks evidence references, and preserves invalid raw outputs. Covered by schema tests; included in commit ea90ed6. -->
- [x] Implement UTF-8 JSONL reading/writing and validation commands.
  <!-- Completed 2026-11-12: src/logmind/jsonl.py and cli.py validate records, duplicate IDs, scenario split isolation, and prediction references; fixture validation verified. Included in commit ea90ed6. -->
- [x] Add focused tests for contracts, JSONL utilities, and CLI behavior.
  <!-- Completed 2026-11-12: 30 tests pass; coverage includes invalid types, missing fields, evidence references, prompt-input separation, and split leakage. Included in commit ea90ed6. -->
- [x] Document setup and developer commands in README and Makefile.
  <!-- Completed 2026-11-12: Makefile provides help, setup, checks, formatting, builds, schema export, validation, and CLI help; README documents targets and overrides. Ruff checks, tests, build, export, and fixture validation verified. Included in commit ea90ed6. -->

### 2. Synthetic data generation (complete)

- [x] Draft the causal scenario catalogue, labeling policy, and proposed split/variant counts.
  <!-- Completed 2026-11-12: data/scenarios/README.md defines 36 answerable scenarios, six insufficient-evidence scenarios, proposed split assignments, and a 150-record plan. Human review, executable templates, generation, and frozen artifacts remain pending. -->
- [x] Implement seeded generation for all six incident classes.
  <!-- Completed 2026-11-12: src/logmind/generation.py and logmind generate produce baseline/wording/noisy/long variants from the 42 reviewed templates using local seeded RNGs; make generate provides the documented entry point. tests/test_generation.py verifies byte reproducibility, seed effects, and output protection. -->
- [x] Review and accept the five design policies for split limitations, probes, configuration labels, OOM claims, and diagnostic reason codes.
  <!-- Completed 2026-11-12: project owner accepted these decisions and requested closure; data/scenarios/README.md records each decision with completion evidence. Concrete causal-template review remains open. -->
- [x] Review all 42 baseline templates and record reviewer/method; six scenarios per class and six insufficient-evidence scenarios, with two of each per split.
  <!-- Completed 2026-11-12, Codex under project-owner authorization: all 42 baselines reviewed with bounded diagnoses/information gaps, gold excerpts, read-only checks, and dated per-template acceptance evidence linked in data/scenarios/templates/README.md. No independent human review or live-cluster replay is claimed. -->
- [x] Review crash-01 and create, validate, and review crash-02.
  <!-- Completed 2026-11-12: project owner authorized accepting passing agent reviews; templates/README.md records Codex assessments and completion evidence for both migration-conflict templates. Both are assigned to train; remaining templates and generator are pending. -->
- [x] Create and review crash-03 through crash-06 and all six OOM templates.
  <!-- Completed 2026-11-12, Codex under project-owner authorization: ten fictional records added, with per-template evidence, read-only checks, withheld claims, and completion comments in templates/CRASH_AND_OOM_REVIEW.md. tests/test_templates.py verifies schema, catalogue split, identity/timing, recovery/init attribution, and enriched OOM measurements. -->
- [x] Create and review image-01 through image-06.
  <!-- Completed 2026-11-12, Codex under project-owner authorization: six fictional pull-failure records cover manifest absence, unauthorized access, DNS failure, TLS trust failure, platform mismatch, and rate limiting; templates/IMAGE_PULL_REVIEW.md records causal evidence and completion comments. Authored-template tests verify schema, split, pull identity/timing, platform mismatch evidence, and credential-reference boundaries. -->
- [x] Create and review all six probe, configuration, scheduling, and insufficient-evidence templates.
  <!-- Completed 2026-11-12, Codex under project-owner authorization: 24 baselines added, with individual assessments in PROBE_REVIEW.md, CONFIG_REVIEW.md, SCHEDULING_REVIEW.md, and INSUFFICIENT_EVIDENCE_REVIEW.md. tests/test_templates.py verifies full catalogue coverage, split balance, reference/probe semantics, node exclusions, and preserved information gaps. -->
- [x] Amend the catalogue with migration Job failures and ordinary OOM cases, and create the first concrete baseline template.
  <!-- Completed 2026-11-12: data/scenarios/README.md draft v3 incorporates the agreed amendments; templates/crash-01.jsonl is a fictional duplicate-column migration failure with gold evidence and read-only checks. Existing incident validation passed; human template review and generation remain pending. -->
- [x] Assign baseline splits by scenario_id before variant generation.
  <!-- Completed 2026-11-12: all 42 template IDs match the catalogue; train, validation, and test each contain two baselines for each of seven labels. The full authored-template suite checks assignment and unique incident/scenario IDs. This does not freeze the held-out dataset. -->
- [x] Preserve scenario IDs and split isolation through all generated variants.
  <!-- Completed 2026-11-12: generated records retain baseline scenario_id/split; tests compare all variants with their baselines, enforce a single split per scenario, and verify split JSONL files against the combined dataset. -->
- [x] Generate roughly 120–180 balanced records, including incomplete, noisy, long, and ambiguous cases.
  <!-- Completed 2026-11-12: data/generated/v1-seed42 contains 150 candidate records from 42 scenarios, 50 per split; each answerable class has 24 records plus six incomplete/ambiguous abstention records overall. Manifest records source/template hashes, file checksums, and distinct scenario/variant counts. Dataset is not frozen. -->
- [x] Freeze the held-out set and record dataset checksums and scenario/variant counts.
  <!-- Completed 2026-11-12: audited seed-42 data and froze data/frozen/v1 with 150 records/42 scenarios and 50 records/14 scenarios per split. Frozen manifest preserves candidate hashes/settings and a source/template/dependency bundle; make verify-dataset checks integrity, counts, split membership, and provenance. Reproduction is verified from a writable copy of captured inputs. No rules/model evaluation or test-based tuning has occurred. -->

### 3. Rules baseline and evaluation pipeline (complete)

- [x] Implement deterministic rules that run on CPU without a live cluster.
  <!-- Completed 2026-11-12: src/logmind/rules.py consumes PromptInput only, honors selected attempt/container scope, uses direct diagnostic events/terminations, and abstains for incomplete/conflicting evidence. Tested on train/validation and handcrafted cases; held-out test is not scored. -->
- [x] Save rule predictions as JSONL using the existing schemas and utilities.
  <!-- Completed 2026-11-12: pipeline.py, logmind predict-rules, and make rules save raw PredictionRecord envelopes, valid convenience predictions, revision/data hashes, timings, source copies, metrics, and a blank review worksheet. Existing run directories are protected from overwrite. -->
- [x] Implement accuracy, six-class macro-F1, class support, confusion matrix, validity, and abstention reporting; count invalid predictions as incorrect.
  <!-- Completed 2026-11-12: evaluation.py reparses authoritative raw responses, retains all incidents in denominators, invalidates bad references, rejects duplicate/unknown/mixed-run inputs, and separates ambiguity-group abstentions. logmind evaluate and make evaluate reproduce the validation metrics; reports/rules-v1-validation.json records N=50 and accuracy/macro-F1/validity=1.0. -->
- [x] Implement automatic hallucination flags and document a manual-review rubric and sample selection.
  <!-- Completed 2026-11-12: automatic flags cover nonexistent evidence IDs, explicitly quoted unobserved resource names, and explicit exit/restart numeric contradictions. experiments/REVIEW_PROTOCOL.md preregisters deterministic class/invalid/abstention sampling and factual/recommendation review. Worksheets remain unfilled and reviewed_hallucination_rate is null; actual reviewed measurement remains in Phase 0 step 5. -->
- [x] Add rules and metric tests, including ambiguous and invalid-output cases.
  <!-- Completed 2026-11-12: test_rules.py, test_evaluation.py, and test_pipeline.py cover gold-field independence, selected-attempt filtering, conflict/137 abstention, hand-calculated F1, malformed/schema/reference/missing outputs, authoritative raw responses, review sampling, and validation CLI roundtrips. -->

### 4. Local model baseline (complete)

- [x] Inspect WSL CPU, RAM, and NVIDIA GPU visibility.
  <!-- Completed 2026-11-12: inspection found i9-13900H with 8 logical CPUs exposed, 31 GiB RAM, and RTX 5060 Laptop GPU with 8 GB VRAM via nvidia-smi. Recorded in README; PyTorch execution remains unverified. -->
- [x] Select an initial small instruction model and runtime stack.
  <!-- Completed 2026-11-12: selected Qwen3-1.7B with thinking disabled, using PyTorch and Transformers. Recorded in README; compatibility, memory fit, and exact revisions remain open below. -->
- [x] Verify CUDA execution and model memory fit with a compatibility smoke test; pin model dependencies.
  <!-- Completed 2026-11-12: CUDA BF16 matrix check and two development-case inference smokes passed, including a 4179-token input. PyTorch 2.7.1+cu128 and Transformers 4.57.6 are pinned in the optional model extra/uv.lock. All 50 held-out inferences completed with zero runtime errors; model-smoke.json and phase0/model-test telemetry retain evidence. -->
- [x] Pin exact model and tokenizer revisions.
  <!-- Completed 2026-11-12: both Qwen/Qwen3-1.7B model/tokenizer revisions are 70d244cc86ccca08cf5af4e1e306ecf908b1ad5e in experiments/configs/qwen3-1.7b-zero-shot-v1.json. Downloads use that commit and inference uses cached files with trust_remote_code=false. -->
- [x] Implement a fixed zero-shot prompt and decoding settings, using only prompt-visible inputs.
  <!-- Completed 2026-11-12: prompts.py builds only PromptInput; thinking=false, greedy decoding, BF16/SDPA, seed 42, four threads, 512 generated-token cap, and no input truncation/repair are fixed. experiments/configs/phase0-evaluation-lock.json pins prompt/model/rule/evaluator/benchmark sources before held-out predictions. -->
- [x] Persist raw responses, validation errors, revisions, prompt version, decoding settings, and timing for every model prediction.
  <!-- Completed 2026-11-12: model_pipeline.py stores all 50 raw PredictionRecord envelopes, token/memory/timing telemetry, config/source snapshots, and exact revisions. Five Markdown-fenced JSON outputs remain invalid and incorrect; no repair or substitution was performed. -->

### 5. Frozen evaluation and benchmarking (complete)

- [x] Evaluate rules and model baselines on the same frozen held-out set.
  <!-- Completed 2026-11-12: both runs use frozen v1 test.jsonl checksum 80ee3bf10203c44a11f8afdb61c226d18f47cd30e9e1289b3404b02d97084c86, N=50 across 14 scenarios. Rules accuracy/macro-F1=1.0/1.0; Qwen accuracy/macro-F1=0.5/0.4820987654 with 90% validity. Archived raw runs and reviewed summaries are in experiments/reports/phase0. No test-driven changes to the locked sources were made. -->
- [x] Benchmark a fixed subset with warm-up, separate cold/warm measurements, and at least three repetitions per configuration.
  <!-- Completed 2026-11-12: both backends ran the same seven hash-selected test inputs three times per case/mode, yielding 21 cold and 21 warm measurements per backend. Cold uses a fresh process/model per case; warm discards an explicit warm-up. Every measured raw response and input is archived in experiments/reports/phase0/benchmark. OS caches were not flushed. -->
- [x] Record end-to-end median/p95 latency, token counts, throughput, CPU peak RSS, and GPU memory.
  <!-- Completed 2026-11-12: model cold median/p95=19.005/23.188s and warm=10.144/12.776s; rules cold=0.125268/0.135431s and warm=0.000290/0.000375s. Benchmark summary records sampled/lifetime RSS, CUDA allocated/reserved peaks, token counts/throughput, and environment. The report distinguishes the seven short/non-long inputs from the full-test maximum context/memory. -->
- [x] Review the preregistered hallucination sample and publish the numerator, denominator, and reviewer rubric.
  <!-- Completed 2026-11-12: preregistered sample selection yielded 14 records per backend, including invalid/abstained outputs when present. Case-by-case Codex agent review reports unsupported factual claims in 0/14 rules and 9/14 model outputs, with support/relevance/safety ratings and examples. review.py validates unchanged sample facts and complete ratings. This is single-agent review, not independent human review or a production-rate estimate. -->
- [x] Publish N, accuracy, macro-F1, validity, hallucination rate, latency, and memory alongside configurations and environment metadata.
  <!-- Completed 2026-11-12: experiments/PHASE0_REPORT.md and reports/phase0/phase0-summary.json publish all measured results and limits; raw runs, per-class supports/confusions, exact settings/source/dependency pins, hardware, and reviewed numerators/denominators are retained. Reviewed rate is explicitly single-agent assessment, not independent human review or a production estimate. -->
- [x] Verify that another person can regenerate data and rerun both baselines and metrics from documented commands.
  <!-- Completed 2026-11-12: experiments/PHASE0_REPRODUCE.md documents the complete workflow. From a writable copy of reports/phase0/reproduction, a fresh core-only environment regenerated data/manifest byte-for-byte, verified the frozen pin, reproduced rules test accuracy 1.0, and recomputed model metrics accuracy 0.5. Installing the optional pinned runtime then completed GPU inference from the captured source/config without errors. reproduction-check.json and reproduced-model-smoke.json retain evidence; full original GPU runs/benchmarks are archived. -->

Done means another person can regenerate the data and rerun both baselines and metrics from documented commands. The rules baseline should work on CPU without a live Kubernetes cluster.

## Phase pre-1: local web UI (complete)

The local diagnosis and experiment workbench is complete and verified before Phase 1. It presents the existing Python pipeline and archived results; Phase 0 data, source pins, metrics, and evidence remain unchanged. docs/WEB_UI_HANDOFF.md documents usage, supported scope, and repeatable acceptance; docs/WEB_UI_ACCEPTANCE.json retains the verification matrix and exact runtime source fingerprints.

### 1. Scope and architecture

- [x] Select and document a lightweight UI stack, screen layout, and API/service boundaries before implementation.
  <!-- Completed 2026-11-12: docs/WEB_UI.md selects FastAPI/Uvicorn with packaged HTML/CSS/JavaScript, a responsive workspace shell, and Python service adapters. src/logmind/web implements the initial overview and read-only status/dataset endpoints. -->
- [x] Reuse existing schemas, predictors, evaluator, review validator, and frozen-data verification; keep diagnosis/scoring logic out of UI components.
  <!-- Completed 2026-11-13: core schemas/readers, verify_frozen, rules.predict, LocalModel.predict, model_run_manifest, and parse_response serve browsing/inference. Comparison renders original archived evaluator results with full denominators; new worksheets use CompletedReview/summarize_reviews. UI components format data without implementing scoring/diagnosis. -->
- [x] Make UI dependencies optional so CPU CLI commands remain usable without the web or model extras.
  <!-- Completed 2026-11-12: pyproject.toml defines a separate web extra, web-test group, and logmind-web entry point; core imports and CLI dependencies remain independent. Exact packages are locked in uv.lock. -->
- [x] Run locally on loopback by default; defer hosted deployment, multi-user accounts, and live-cluster collection to separate scope.
  <!-- Completed 2026-11-12: logmind-web binds Uvicorn to 127.0.0.1 with one worker; allowed-host middleware restricts local hostnames. docs/WEB_UI.md records excluded deployment and cluster features. -->
- [x] Define a small MVP: incident browser, diagnosis workspace, run comparison, and review worksheet. Defer operational monitoring and cluster management.
  <!-- Completed 2026-11-12: docs/WEB_UI.md defines four workflows, screen layout, API/core responsibilities, artifact boundaries, and the single-worker plan. The shell clearly labels unimplemented workflows. -->

### 2. Incident input and evidence browser

- [x] Browse frozen incidents by split, scenario, category, and variant; default development views to train/validation and make test selection explicit.
  <!-- Completed 2026-11-12: Incidents defaults to validation; native filters support split/scenario/variant and explicitly disclosed gold-category filtering. Test selection displays the held-out-use notice. Each frozen request verifies the published v1 pin. -->
- [x] Accept supplied incident JSON/JSONL through upload or paste, validate with existing contracts, and show actionable field/line errors with an upload-size limit.
  <!-- Completed 2026-11-12: /api/import/validate streams at most 1 MiB and accepts up to 200 Incident or evidence-only PromptInput records. Core readers enforce strict schemas/references, duplicate IDs, and labeled scenario split isolation; errors identify physical JSONL lines/fields. Imports use temporary files and tab memory, leaving datasets unchanged. -->
- [x] Display status, termination, events, logs, and metadata as readable sections with stable observation IDs and container/attempt context.
  <!-- Completed 2026-11-12: grouped evidence retains all observation text/details and IDs; context chips show container/attempt values including zero, and expandable structured details preserve the full record. Empty groups and long logs have readable states/layouts. -->
- [x] Keep gold labels, supporting excerpts, and expected checks in a separate evaluation view; never pass them to either predictor.
  <!-- Completed 2026-11-12: frozen detail exposes only context plus Incident.to_prompt_input(); gold is a separate lazy resource. Supplied evaluation labels occupy a distinct response field/disclosure; unlabeled input gets no manufactured labels. Tests assert the input allowlist; predictors themselves are integrated in step 3. -->
- [x] Render supplied evidence and raw predictor input as escaped text, and document that real workplace snapshots require approval/redaction before import.
  <!-- Completed 2026-11-12: all supplied text/IDs/details/labels/errors use textContent/text nodes. Chromium checks confirm HTML-like logs remain literal text and long unbroken input fits a 390px viewport. Import guidance and docs/WEB_UI.md require approved, redacted snapshots. Raw model-response rendering remains part of step 3. -->

### 3. Diagnosis workspace

- [x] Run CPU rules or the pinned local model on the selected incident; preserve the independent baseline paths without a silent rules fallback.
  <!-- Completed 2026-11-13: evidence-only diagnosis requests launch independent core rules/model adapters in web/worker.py. Model config bytes are checked against the published Phase 0 pin; no prompt changes, repairs, or fallback are introduced. Actual CPU and cached CUDA inference passed through Chromium. -->
- [x] Show model availability, loading/running/completed/failed states, elapsed time, and useful errors without blocking the UI.
  <!-- Completed 2026-11-13: lightweight package/cache checks include all weight shards; device checks/model loading happen only in a subprocess. Polling exposes starting/loading/running/finishing and terminal states, progress, elapsed time, setup/inference errors, and saved failure artifacts. -->
- [x] Serialize model work on the single GPU and prevent duplicate submissions; define cancellation behavior and retain completed records if a job is stopped.
  <!-- Completed 2026-11-13: one worker per checkout, enforced across web processes by inherited POSIX flock; overlapping submissions get HTTP 409. Cancel sends terminate then kill after 3 seconds; graceful server shutdown reaps its worker. Tests verify lock ownership, forced stop, and completed-record retention during a partially finished multi-input job. CLI/other-checkout jobs are outside this lock. -->
- [x] Present category, root cause, uncertainty, explanation, and read-only recommended checks; clearly distinguish abstention, invalid output, and inference failure.
  <!-- Completed 2026-11-13: structured fields/checks and factual-review caveat are displayed; valid abstention, invalid JSON/schema/references, setup failure, and inference failure are distinct. A real Qwen smoke returned fenced JSON, correctly retained as invalid without a synthesized answer. -->
- [x] Make evidence citations clickable so each opens the exact supporting observation; identify nonexistent references instead of hiding them.
  <!-- Completed 2026-11-13: citations focus/highlight exact stable observation IDs. Saved runs restore their own input before rendering links; selecting different evidence hides mismatched answers. Browser/worker tests confirm missing IDs remain visible and invalid. -->
- [x] Expose raw response as escaped text, parse/schema/reference errors, token counts, memory/timing data, and configuration/revision details where available; show unavailable values explicitly.
  <!-- Completed 2026-11-13: expandable text-only disclosures retain raw/errors/telemetry and RunManifest/config/source hashes. Unmeasured values are explicitly unavailable; job wall/model load/inference times are separate and not labeled benchmarks. HTML-like raw output and 390px layouts were verified. -->
- [x] Save each new run separately with existing provenance fields; export authoritative records.jsonl and label valid-only prediction exports clearly.
  <!-- Completed 2026-11-13: UUID directories under experiments/runs/web capture exact PromptInput bytes/checksum, source snapshots/hashes, manifests, records, telemetry, config, and job state. Atomic snapshots preserve partial work; history survives restart. Authoritative exports retain invalid/failed envelopes; valid-only exports exclude parse/schema/reference failures. -->
- [x] Keep recommendations informational; provide no cluster-change or repair execution controls.
  <!-- Completed 2026-11-13: recommended checks are read-only text; service routes only validate, diagnose, inspect, cancel owned workers, and export local artifacts. No cluster client or repair execution is added. -->

### 4. Comparison and review

- [x] Open archived Phase 0 reports read-only and compare rules/model outputs for the same incident side by side with shared evidence.
  <!-- Completed 2026-11-13: Compare lists all 50 held-out cases, displays matching raw/parsed records with shared evidence/citations and a separate gold disclosure, and downloads verified archived reports without running inference. -->
- [x] Display full-N accuracy, macro-F1, supports/confusion matrix, validity, abstention, and reviewed numerator/denominator using existing evaluator results.
  <!-- Completed 2026-11-13: original evaluator artifacts retain N=50, six-class supports/macro-F1, full confusion matrices including invalid outputs, validity, and abstention. Separate completed agent-review summaries show 0/14 and 9/14; original null reviewed rates remain null. Tests compare displayed source values with the existing evaluator. -->
- [x] Show cold/warm benchmark results separately and disclose subset size, repetitions, token range, and environment; do not present a single interactive request as a benchmark.
  <!-- Completed 2026-11-13: benchmark tables separate backend/mode, 21 measurements per mode, seven inputs, three repetitions, median/p95, RSS/CUDA allocation, and input/output token ranges. Policy/environment remain inspectable; interactive diagnosis timings remain separate. -->
- [x] Distinguish automatic flags from completed factual review, and agent review from independent human review; incomplete reviews must not appear as zero hallucinations.
  <!-- Completed 2026-11-13: explicit single-agent attribution/limitations and automatic-flag caveats accompany published rates. Blank/partial/copied-but-unvalidated worksheets have null rates. Agent templates retain reviewer identity/type/date/notes; newly declared reviewer types do not imply independence. -->
- [x] Support editing only review-rating fields, reviewer identity/type/date, and notes; validate against the unchanged preregistered sample before summarizing/exporting a new review artifact.
  <!-- Completed 2026-11-13: strict rating-only patches preserve canonical sample facts, reject outsiders/unknown fields, and require matching revisions. CompletedReview/summarize_reviews validate all 14 original rows before a new UUID export is written. Later edits clear the current summary and preserve earlier checksum-verified exports. -->
- [x] Verify frozen/archive integrity before presenting results as the published baseline, and preserve all existing snapshots and checksum inventories.
  <!-- Completed 2026-11-13: every published comparison/review/report/export request verifies the external dataset/index pins and all 217 archive files, rejecting changed/missing/extra files and symlinks. New worksheets/exports stay under experiments/runs/reviews; tamper tests and before/after archive digests confirm snapshots remain unchanged. -->

### 5. Verification and handoff

- [x] Add documented installation/start commands and a Make target, including CPU-only UI use and optional model setup.
  <!-- Completed 2026-11-12: Makefile adds web-setup, web, and web-check; README and docs/WEB_UI.md document loopback startup, alternate ports/project paths, CPU-only use, and retaining the optional model runtime. -->
- [x] Verify browser flows for incident loading, malformed input, rules prediction, model loading/failure, citation navigation, comparison, review validation, and export.
  <!-- Completed 2026-11-13: scripts/check_web_ui.py provides repeatable isolated acceptance; CPU mode passed 9 checks and GPU mode passed 10. Verified supplied/frozen inputs, actual rules and pinned CUDA inference/cancellation, setup failure without fallback, citations, N=50 comparison, full-sample review exports, reload, and server restart. docs/WEB_UI_ACCEPTANCE.json records exact outcomes/source hashes. -->
- [x] Check useful empty/error states, keyboard navigation, and readable layouts for long logs on desktop and narrow screens.
  <!-- Completed 2026-11-13: headless Chromium acceptance at 1440px/390px verifies keyboard skip/navigation/submission, long unbroken logs, escaped HTML-like evidence, unavailable data/archive/model states, unchanged prior collections after malformed import, narrow tables/forms, and no page-script errors. Earlier API/browser checks cover empty filters and revision conflicts. -->
- [x] Confirm UI integration does not leak gold fields, alter full-denominator scoring, execute repairs, or change frozen artifacts; retain the existing CLI/test checks.
  <!-- Completed 2026-11-13: every acceptance prediction submission is restricted to backend plus PromptInput; published N=50 metrics and existing full-sample review validation are preserved. Both browser modes verify before/after sealed inventories; all 7 active Phase 0 source/config pins remain unchanged. Fresh core-only make check passes 181 tests with 3 optional web modules skipped; CPU web make web-check passes all 235 tests. Installed wheel serves packaged assets and verified comparison. No repair controls/routes were added. -->
- [x] Record screenshots and a short walkthrough; update README and CODE_FLOW.md with the implemented UI/service flow.
  <!-- Completed 2026-11-13: docs/screenshots and docs/WEB_UI.md cover all four workflows; docs/WEB_UI_HANDOFF.md gives the short walkthrough, commands, limits, and verification matrix. docs/WEB_UI_ACCEPTANCE.json records both browser runs, artifact hashes, environment, and source fingerprints. README/CODE_FLOW.md explain startup, adapters, and the optional acceptance runner. -->

Done means a user can start the local UI, inspect a supplied incident, run an available baseline, trace its evidence, compare saved outputs, and export a validated run/review without using CLI commands for those interactions. UI work must not introduce new prompt/model configurations or change the published Phase 0 comparison; such experiments belong to Phase 1.

## Phase 1: prompts and context reduction

Complete. experiments/PHASE1_REPORT.md records the validation-selected candidate,
locked confirmation, repeated cold/warm benchmarks and factual review. Selection
saved 34.75% test input tokens and retained all 174 original gold excerpts, but
confirmation accuracy fell from 50% to 46%; no overall improvement is established.
Prior test visibility and single-agent review limitations remain explicit. Earlier
completion comments below describe the state at each step; existing archives are
unchanged and the captured bundle reproduces the final locked experiment.

- [x] Compare raw zero-shot input with structured status/events/logs.
  <!-- Completed 2026-11-13: phase1-format-v1 compared the exact full JSON reference with grouped evidence on all 50 validation incidents / 14 scenarios, using identical system instructions and the pinned model/runtime. Accuracy was 17/50 vs 18/50; validity was 36/50 vs 33/50. Both retained 659 observations and 166 gold excerpts. PHASE1_FORMAT_REPORT.md and the checksummed reports/phase1-format-v1 archive retain raw outputs, telemetry, source/configuration snapshots, and failed-attempt provenance. No final format selected; factual review, context selection, and final test confirmation remain pending. -->
- [x] Implement a context selector retaining termination reasons, warnings, errors, and nearby context.
  <!-- Completed 2026-11-13: context-v1 preserves metadata/status/termination, diagnostic signals, structured log measurements, stream boundaries and two same-stream neighbors; keeps ambiguity, logs all keep/drop reasons and falls back to full input. Four full/selected presentation arms have visibility-correct reference validation, per-arm input checksums and selection timing. Train/validation audits retain all 166 gold excerpts each, but also all 668/659 observations: this conservative policy gives no frozen-corpus compression. The separate augmented-train GPU probe drops six routine records and reduces input from 3535 to 3307 tokens without inference errors. PHASE1_CONTEXT_REPORT.md records the limitation and verification; final quality/review/benchmark work remains open. -->
- [x] Add a versioned policy for filtering non-diagnostic workload notes and audit its reduction.
  <!-- Completed 2026-11-13: context-v2 drops only allowlisted complete documentation/display notes with matching source/details/text and no diagnostic signal. Unknown metadata/configuration and context-v1 behavior remain protected. Train retains 246/668 observations; validation retains 242/659; both retain all 166 original gold excerpts. Cached-tokenizer validation totals fall 35.64% in original JSON and 33.94% in grouped format, without model weights or inference. PHASE1_CONTEXT_V2_REPORT.md and its checksummed audit archive record source/configuration pins, decision traces and all token counts. Model-quality, factual-review and latency conclusions remain pending. -->
- [x] Run the matched context-v2 validation comparison and complete factual review.
  <!-- Completed 2026-11-13: all four fixed arms ran on 50 validation incidents / 14 scenarios (200 predictions, no inference errors). Full/selected JSON accuracy was 17/50 vs 19/50 with validity 36/50 vs 37/50; grouped accuracy was 18/50 vs 18/50 with validity 33/50 vs 37/50. Selected arms retain all 166 original gold excerpts and save 35.64% / 33.94% input tokens. All 52 outcome-stratified reviews passed validation: sampled unsupported claims 3/13 vs 3/13 for JSON and 5/13 vs 5/13 for grouped; one Codex agent, not independent human review. Single-pass warm latency did not show a consistent benefit. PHASE1_CONTEXT_V2_VALIDATION_REPORT.md and the checksummed raw/review archive retain the complete evidence. Final configuration, repeated benchmarks and test confirmation remain open. -->
- [x] Lock the validation-selected candidate and final confirmation/benchmark protocol.
  <!-- Completed 2026-11-14: selected-v2-zero-shot-v1 is the provisional candidate by the preregistered validation-accuracy metric (19/50 vs 17/50 reference), with the same sampled unsupported-claim count. PHASE1_FINAL_PROTOCOL.md and phase1-final-v1.json fix reference/candidate, runtime/source/dependency/data pins, prior test visibility, exact eight-case category/hash-plus-long-context benchmark subset, three cold/warm repetitions and unchanged factual-review policy before new test inference. The separate final runner rejects post-lock source/input/config changes; cold memory includes model load. -->
- [x] Measure evidence retention, input tokens, accuracy, hallucinations, and latency on the same model revision and test set.
  <!-- Completed 2026-11-14: locked full/selected original-JSON confirmation covered all 50 test cases / 14 scenarios (100 predictions). Reference accuracy/validity: 25/50 and 45/50; candidate: 23/50 and 43/50. Selection retained 174/174 original gold excerpts and saved 34.75% total input tokens; both arms made no valid abstentions. All 28 sampled single-agent reviews validated, with 8/14 unsupported-claim flags per arm; one reference judgment differs from its unchanged Phase 0 review and is documented. Three repetitions over eight matched cases produced 24 cold and 24 warm measurements per arm (96 total), with similar median latency, worse candidate p95 and lower candidate peak allocated VRAM. All measured inference-error counts are zero. PHASE1_REPORT.md and reports/phase1-final-v1 retain raw outputs, decisions, metrics/reviews, per-case benchmark strata and a verified captured reproduction bundle. All 237 final archive checksums verify; 291 tests/lint/builds passed; prior archives/data/source pins remain intact. No test-based retuning or training was performed. -->

Phase 2 progress is recorded below; the completed Phase 1 configuration and
archives remain fixed.

## Phase 2: LoRA or QLoRA

Complete under the documented pre-test warm-order amendment. The final report
(experiments/PHASE2_FINAL_REPORT.md) records 82% test accuracy (41/50) versus 50%
base (25/50), but validity fell 45/50 → 44/50, sampled unsupported factual claims
remained 8/14 per arm and observed unmerged-adapter inference was slower. Both
arms failed both ambiguity abstentions. All quality/review/benchmark artifacts and
CPU reproduction checks are archived; prior test visibility, synthetic correlation
and single-agent review remain explicit. Phase 3 is future work. Earlier comments
record each step's state at completion.

- [x] Complete Phase 0 before training and choose LoRA or QLoRA based on measured VRAM.
  <!-- Completed 2026-11-14: Phase 0/1 were complete before the fixed train-only pilot. BF16 LoRA rank 8 across attention/MLP projections, batch 1 with accumulation 4 and gradient checkpointing completed three optimizer steps / 12 microbatches on the longest full train sequence (4362 tokens). Peak allocated/reserved VRAM was 4.850/5.113 GiB, with finite gradients and changed adapter parameters; estimated headroom 1.755 GiB exceeded the preregistered 512 MiB threshold. Choose BF16 LoRA for the next experiment; QLoRA was not needed or measured. No adapter saved or validation/test inference performed. PHASE2_MEMORY_REPORT.md and the checksummed 109-file archive retain settings, raw evidence and a CPU-verified captured reproduction bundle. All 294 tests, lint/format and builds passed; prior archives remain unchanged. -->
- [x] Audit train supervision for factual support, read-only checks and completion lengths; resolve the 514-token target against the 512-token generation budget.
  <!-- Completed 2026-11-14: gold-excerpts-v2 removes only duplicated root-cause prose from explanations; all other supervised fields, literal gold excerpts and full original prompts remain unchanged. All 50 train cases / 14 scenarios passed strict/reference and single-agent factual/read-only-check review, with exact worksheets and variant invariants archived. Maximum completion including EOS is now 484 (previously 514), maximum sequence 4327 (previously 4362); no truncation or generation-cap increase. PHASE2_TARGET_REPORT.md and the checksummed 16-file archive retain evidence. All 297 tests, lint/format and builds passed. No validation/test targets or inference, gradients or adapter checkpoint. -->
- [x] Lock the full training, validation/checkpoint selection and final evaluation protocol before full training.
  <!-- Completed 2026-11-14: PHASE2_TRAINING_PROTOCOL.md and phase2-lora-v1.json fix BF16 LoRA rank 8/alpha 16/dropout 0.05, AdamW 2e-4, three epochs, batch 1/accumulation 4 with actual-size tail scaling (39 optimizer steps), seed/order, approved v2 targets and unchanged full-input/512-token decoding. Selection requires all three validation epochs: greatest correct count over 50, then valid outputs, then earliest epoch. A fresh base control, selected-adapter hash lock before one final confirmation, unchanged factual review and fixed eight-case repeated benchmarks are preregistered; prior test visibility remains disclosed. The scientific plan pins 21 preparation/dependency/protocol files and reviewed-data archives and verifies on CPU; it does not yet pin the unimplemented runner. A separate all-execution-source lock is required before gradients. Plan SHA256 f10f7806c801354998595c1b2a37d7b2b3dd78afbcc3e5ceace8fa9e8fee6b58. All 299 tests, lint/format and builds passed; no full training, adapter checkpoint or new validation/test inference. -->
- [x] Implement/test the training runner and lock its execution sources before full-training gradients.
  <!-- Completed 2026-11-14: the train/validation-only runner verifies the unchanged scientific plan, approved targets and 52 execution files plus installed runtime before loading weights. It implements deterministic three-epoch/39-update training with actual-size tail averaging, adapter-only optimization, atomic partial progress, three sealed safetensors checkpoints and 200 full-denominator validation predictions with RNG restoration. Parent selection verifies checkpoint/source identities and recomputes metrics from raw records; there is no test mode or resume. All 305 tests, lint/format and builds passed, including actual tiny Qwen3/PEFT CPU updates, frozen base, AdamW-state retention, adapter reload/logits and cached generation, plus fake orchestration/tamper/failure tests. Actual-runtime CPU preparation and a writable captured-source reproduction passed all 14 training tests and all 50 target/token-ID checks. PHASE2_RUNNER_REPORT.md and the readiness archive record evidence. Execution-lock SHA256 6ec7c03a74f334bff99310b6da9fe10a48a901c487b97a53bd81606e187b72e3. No full CUDA experiment, experiment adapter or new dataset inference was performed. -->
- [x] Train on train scenarios and select a checkpoint using validation and the same JSON output schema.
  <!-- Completed 2026-11-14: the fixed run completed three epochs, 39 updates, 150 train visits, 200 validation predictions and four discarded train warmups with zero inference errors. All 50-case validation denominators were retained: base 17 correct / 36 valid; epochs 1, 2, 3 scored 17/25, 41/47, 40/47 correct/valid. The preregistered primary metric selected epoch 2; no tie-break, retuning, repairs, truncation or test inference. All 50 base raw responses match the prior Phase 1 validation reference. The report and 431-entry archive preserve raw results, checkpoint inventories and a captured-source CPU reproduction of metrics/selection. Adapter tensors remain locally retained at published paths/hashes, outside Git. -->
- [x] Lock the selected adapter and final execution sources, then evaluate once on held-out test using the same JSON output schema.
  <!-- Completed 2026-11-15: phase2-final-v1.json locked epoch 2's checkpoint inventory, published validation selection, all final execution sources/settings/data/runtime and review/benchmark policies before new inference. All 50 test cases per arm ran once with unchanged full input and 512-token decoding: base 25 correct / 45 valid, adapter 41 / 44; six-class macro-F1 0.4821 → 0.8839, zero inference errors. No test-based retuning/repairs/re-training; both ambiguity abstentions failed. Paired correctness: 19 both, 6 base-only, 22 adapter-only, 3 neither. Prior test visibility remains disclosed. Raw outputs and selected adapter/tensor provenance are archived. -->
- [x] Record adapter settings, epochs, batch size, sequence length, seed, checkpoints, hardware, and peak memory.
  <!-- Completed 2026-11-14: all fixed LoRA/AdamW settings, seed/epoch orders, 8192-token rejection ceiling with actual 4327-token maximum, batch 1 / accumulation 4 including two-example tails, all 39 step losses/times/memory and three adapter checkpoint inventories were captured. RTX 5060 Laptop GPU / driver 621.14: training peak allocated/reserved CUDA 4.836/6.295 GiB; sampled RSS 2.163 GiB and worker-lifetime RSS 4.050 GiB. Every checkpoint has 8,716,288 finite adapter parameters; tensor locations, sizes and hashes are archived, and copied-source CPU verification passed. Validation telemetry is not the deferred isolated inference benchmark. -->
- [x] Assess results with distinct held-out scenarios; account for inflation from near-duplicate synthetic variants.
  <!-- Completed 2026-11-15: final per-class/confusion/ambiguity metrics and a per-scenario correct/N table cover all 14 test scenarios, disjoint from train/validation IDs. Gains and regressions remain visible, including crash-05 4/4 → 1/4 and schedule-05 4/4 → 2/4. Correlated variants, authored synthetic coverage, previously visible test and absent train/validation target-ambiguity support are explicit limits; no production or statistical generalization guarantee. -->
- [x] Complete final factual review and repeated cold/warm inference measurements.
  <!-- Completed 2026-11-15: all 28 stratified worksheets validated: 8/14 unsupported-claim flags in each arm, one agent; reference judgments carried forward only after exact equality of all 50 raw outputs and all 14 immutable review facts, adapter reviewed fresh. Both had safe read-only checks in 14/14 reviewed outputs, with relevance 12/14 vs 11/14. Eight fixed benchmark inputs × three repeats produced 24 observations/arm/mode (96 total), zero errors. Cold median/p95 base 18.75/21.12 s vs LoRA 29.43/52.05 s; warm 10.96/14.96 vs 21.41/46.66 s. Cold arm order alternated; isolated warm blocks and their order confound were documented/locked before test. All benchmark raw outputs matched confirmation. Captured-source CPU metrics/review/benchmark reproduction passed; 948-entry archive externally pinned. -->
- [x] Prepare the presentation and source evidence for the completed experiment.
  <!-- Completed 2026-11-15: presentation/ contains 12 slides in editable-text PowerPoint and matching PDF, speaker notes, chart PNG/SVG sources, evidence JSON and visual previews. Accuracy gains, unchanged sampled factual-claim rate, validity/abstention failures, slower inference and study/order limitations are explicit. Phase 3 remains unperformed future work. -->

## Phase 3: quantization and combined system

- [ ] Compare supported precisions on identical inputs and settings.
- [ ] Measure accuracy, hallucinations, latency, and memory; do not assume 4-bit inference is faster.
- [ ] Report any runtime change as a confound.
- [ ] Combine adaptation, context selection, and quantization only after individual effects are measured.

## Course scope

The CLI and JSONL artifacts remain the reproducible research baseline; the local Phase pre-1 workbench is complete before prompt/context experiments. Keep its scope bounded to the workbench above. Controlled fault injection is optional and should run only in an isolated disposable cluster. One model family and a few carefully measured configurations are more realistic than a broad search. Check actual course deadlines and available compute before promising dates or the 300-500-record target.

## Post-Phase 2 presentation showcase

- [x] Expose the selected epoch-2 LoRA in the diagnosis workspace. <!-- Completed 2026-11-15: checksum-verified worker, adapter provenance, and successful GPU diagnosis of an image-platform failure. -->
- [x] Add an opt-in, read-only live Kubernetes snapshot collector and preview. <!-- Completed 2026-11-15: explicit pod/container selection, bounded optional logs, redaction, restart detection, and a verified app-staging capture; no cluster writes. -->
- [x] Add separate structured JSON decoding for interactive LoRA runs. <!-- Completed 2026-11-15: token constraints, bounded fields, distinct provenance, and valid GPU output on the reported failing snapshot; factual misdiagnosis remains disclosed. -->
- [x] Add a separate application evidence check before accepting showcase diagnoses. <!-- Completed 2026-11-15: reject unsupported current failure claims, preserve model proposals, show category-screen provenance, and save assessments separately. -->
- [x] Prepare a new versioned training set with healthy, recovered, misleading, and missing-evidence examples; keep frozen v1 unchanged. <!-- Completed 2026-11-15: separate abstention-v2 candidate with 50/36/36 train/validation/test records, 36 authored scenarios, train-only v1 baseline replay, agent review, checksums, and offline train token audit. No new model inference or training. -->
- [x] Train and evaluate a new adapter on held-out scenario groups for false alarms and abstention, preserving genuine failure detection. <!-- Completed 2026-11-16: locked fresh rank-8 LoRA run, 39 updates, epoch-3 validation selection, and one-time 36-view matched test per arm; new adapter 17/18 failure diagnoses and 18/18 abstentions versus original 14/18 and 4/18. Same-author synthetic evaluation is not independent human/production validation. -->
