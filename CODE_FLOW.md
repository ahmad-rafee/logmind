# Algorithm and code flow

The optional web entry point is `logmind-web` (`logmind.web.server:main`). It starts
one loopback Uvicorn process, builds the FastAPI application in `web/app.py`, and
serves packaged HTML/CSS/JavaScript. The initial shell calls `/api/status` for
package metadata and `/api/dataset` for counts. `web/service.py` calls the existing
`verify_frozen` with the published v1 manifest pin before returning those counts;
verification failure returns an unavailable state without counts. Startup does not
import Torch or load model weights. Core CLI execution does not import the web
package. Browsing, diagnosis, comparison, and review are integrated. See
[web architecture and usage](docs/WEB_UI.md) for its boundaries.

The incident browser calls `/api/incidents` with a validation default and explicit
split/scenario/variant or evaluation-category filters. Each frozen read verifies
the full dataset against the same published pin. Detail responses separate
context from `Incident.to_prompt_input()`; gold labels are fetched only when the
evaluation disclosure opens. File and paste imports share `/api/import/validate`:
the HTTP adapter caps streamed bytes at 1 MiB, then the service normalizes a single
JSON object or reads JSONL using the existing `read_incidents`/`read_jsonl` contracts
in a temporary directory. Validation includes duplicate IDs, unique observation
IDs, gold references, and labeled scenario split isolation. The result separates
safe predictor input from supplied evaluation labels. Temporary files are removed;
the browser keeps the validated collection only for the tab's lifetime. The UI
groups observations without changing their text/details and uses text nodes for
all supplied content. Browsing/import validation itself does not predict or score.

The diagnosis workspace posts a strict `DiagnosisRequest` (backend plus evidence-only
`PromptInput` objects) to `/api/diagnosis/jobs`. `web/jobs.py` acquires a shared
workspace worker lock, writes a new UUID run directory, and launches
`python -m logmind.web.worker` using the current Python environment. The HTTP
process polls atomic job/progress snapshots without importing Torch. The worker
inherits the lock descriptor until exit, so another web process using this
checkout cannot overlap it. CPU rules use `rules.predict` plus `parse_response`;
model work loads the checksum-pinned existing config, then uses `LocalModel.predict`
and `model_run_manifest`. The two branches have no fallback or output repair.

Each worker captures source hashes and input bytes; `RunManifest.dataset_sha256`
hashes the saved evidence-only `inputs.jsonl`, not a frozen evaluation split.
Records and telemetry are atomically replaced after every completed prediction.
Cancellation terminates the worker, escalates to kill after three seconds if
needed, and retains earlier snapshots. Lifespan shutdown also stops/reaps the
owned worker. Saved records survive restart; orphaned unfinished runs are marked
interrupted. The browser restores a saved run's own input before enabling its
citations, distinguishes invalid output from abstention and execution failure, and
renders raw responses as text. Authoritative record downloads retain failed/invalid
outputs; valid-only prediction exports omit parse/schema/reference failures.
Interactive jobs compute no quality metrics and do not alter published Phase 0
artifacts. [Web documentation](docs/WEB_UI.md) explains the workflow and limitations.

`web/comparison.py` adds the published comparison boundary. Every comparison,
worksheet, and associated export request first calls `verify_frozen` against the
published dataset pin, verifies the external SHA-256 pin for the archive's
`SHA256SUMS`, and checks the exact inventory and bytes of all 217 artifacts.
Only those verified in-memory bytes are parsed or downloaded. The UI renders
original evaluator metrics at N=50 and separate completed agent-review summaries
at N=14; it does not rescore outputs, repair invalid predictions, or interpret a
null reviewed rate as zero. Cold/warm benchmark results retain their own subset,
repetitions, tokens, timing policy, and environment.

Side-by-side records share the same frozen incident and observations. Review
worksheets persist only permitted rating/reviewer fields over the canonical
preregistered sample. A POSIX store lock plus expected revisions prevents lost
updates. Validation reconstructs all original facts, calls `CompletedReview` and
`summarize_reviews` on an exact-byte sample copy, and publishes a new UUID export
under `experiments/runs/reviews/`. The reviewed rate remains null until the whole
sample passes. Editing ratings invalidates the current summary while retaining
earlier export snapshots; stored hashes are checked before downloads. No source
archive, sample, checksum inventory, or published metric is overwritten.

Final browser acceptance is a separate development path:
`scripts/check_web_ui.py` copies the frozen dataset, archive, and fixed configs into
a temporary workspace, starts/stops its own loopback servers, and drives the real
UI with optional Playwright tooling. It verifies downloaded records/reviews using
the core contracts/validator and checks the original sealed inventories before and
afterward. CPU mode covers the complete workbench; explicit model mode adds actual
pinned CUDA loading, inference, and cancellation. Screenshots, exports, logs, and
a success/failure report go into ignored acceptance-run directories. The optional
`browser-test` dependency group is not required by the CLI or web runtime.
[Handoff](docs/WEB_UI_HANDOFF.md) and [recorded evidence](docs/WEB_UI_ACCEPTANCE.json)
capture the completed Phase pre-1 verification.

Phase 1 development starts at `phase1-audit` / `phase1-run`. `phase1.py` verifies
the fixed experiment/model/dataset pins, rejects test inference, captures original
inputs/messages/source hashes before inference, and evaluates both arms using the
existing full-denominator evaluator. `phase1_prompts.py` either returns the exact
legacy message list or groups the same IDs/text/details by kind. An audit reconstructs
all supplied facts and measures gold-excerpt retention outside the prompt.
`phase1_runtime.py` temporarily installs an instance-local tokenizer message adapter
around `LocalModel.predict`, then restores it in `finally`; the original legacy
prompt/runtime files and generation settings remain unchanged. One shared model,
discarded train warmups, and alternating arm order provide a matched development
comparison. Raw records/errors/telemetry and review worksheets are saved per arm;
unreviewed factual-support rates remain null.

`context_selection.select_context` accepts only `PromptInput`. It preserves anchors,
diagnostic signals, structured log measurements, stream boundaries and two nearby
event/log records in the same stream, while retaining original contents and order.
Every observation has a keep/drop reason. Missing/conflicting targets are preserved;
selection never calls the rules classifier or infers a cause. If no anchors/signals
exist, it returns the full input explicitly.

`phase1-context-v1.json` enables four full/selected arms with rotated order. Each
arm has its own evaluator input and checksum. Selected runtime parsing and offline
evaluation validate citations against the selected observations. Original full
gold stays at the run root for retention audits; only available gold excerpts enter
the arm's reference/review context. Selection time is added to selected-arm latency.
The initial policy retains every observation in frozen v1 train/validation; its
ability to remove routine interior logs is checked by a separate augmented-train
probe in `scripts/check_context_selection.py`, without quality or benchmark claims.

`context-v2` removes only allowlisted documentation/display workload notes whose
source, exact detail fields, complete note prose and displayed text agree, with no
diagnostic signal. Other metadata stays protected. `selector_config` maps the new
`selected-v2-*` arm names to v2; existing selected arm names still use v1.
`phase1_tokens.measure_tokens` verifies a prepared audit's source/config/input and
message hashes, loads only the pinned cached tokenizer, then counts complete chat
input tokens on CPU using the same template/special-token settings as inference.
It saves per-case counts in `token-audit.json`, without loading model weights or
generating predictions. The original gold remains the retention denominator.

`phase1-final-lock` fixes the validation-selected original-JSON candidate, full
reference, source/dependency/protocol/data hashes and eight benchmark cases.
`phase1_final.py` prepares actual per-arm contexts and original-gold retention
audits before weights load. Its worker runs the 100-prediction test confirmation,
48 cold calls in fresh processes and 48 warm calls in one shared model. The cold
adapter forwards `reset_peak_memory=False` to include model-load allocation peaks;
warm behavior retains per-prediction resets. Repeated benchmark cases are summarized
separately and never replace the full 50-case confirmation denominator. Worker
input/source checks reject post-lock changes before loading the model.

The record envelope retains a parsed response with the wrong incident ID when
reference errors are present. Evaluation reparses its raw response, detects that
mismatch again, and counts it as invalid in the full denominator. This lets an
experiment continue without correcting or dropping the model's answer.

LogMind takes a supplied Kubernetes incident snapshot and returns a diagnosis with supporting observation IDs and read-only checks. It does not collect live cluster data or execute repairs. Phase 0 compares two independent baselines on the same frozen incidents: deterministic Python rules and an unmodified local Qwen3-1.7B instruction model.

```mermaid
flowchart TD
    A[JSONL incident snapshot] --> B[Strict Incident validation]
    B --> C[PromptInput: incident ID and observations only]
    C --> D[Rules: select scope and match diagnostic evidence]
    C --> E[Model: fixed prompt and pinned local inference]
    D --> F[Raw response and PredictionRecord]
    E --> F
    F --> G[Reparse JSON, validate schema and input references]
    G --> H[Classification, validity and abstention metrics]
    G --> I[Fixed sample and factual-support review]
```

The model does not receive the rules answer, and the rules do not repair the model answer. There is no hybrid fallback in Phase 0.

## 1. Data preparation

[generation.py](src/logmind/generation.py) loads all 42 reviewed baseline files, validates their category/scenario/split assignments, and creates 150 records:

- 36 answerable scenarios × four variants: baseline, wording, noisy, and long.
- Six insufficient-evidence scenarios × one baseline, preserving the information gap.

Every variant keeps its scenario ID and split. A local random generator derives its seed from the configured seed, scenario ID, variant, and generator version. Incident IDs are opaque hashes of the same inputs. Stable ordering and isolated random generators make regeneration reproducible without changing Python's global random state.

Wording changes only allowlisted metadata/status framing and updates any affected gold excerpts. Noise adds 2–4 benign supplied workload notes; long variants add 32. Original diagnostic observations and structured facts remain. These are conservative input variants, not independent causal incidents.

[freezing.py](src/logmind/freezing.py) audits counts, checksums, unique IDs, evidence references, split membership, and exact regeneration. It creates a separate frozen release containing the unchanged JSONL bytes, manifests, hashes, and reproduction inputs. Verification detects changes relative to the manifest/pin; it is not filesystem write protection or a digital signature.

Entry commands: `make generate`, `make freeze`, and `make verify-dataset`.

## 2. Input boundary and schemas

[schemas.py](src/logmind/schemas.py) defines the contracts:

| Type | Purpose |
| --- | --- |
| Incident | Observations plus gold labels, root cause, supporting excerpts, expected checks, scenario ID, split, and tags. |
| PromptInput | Only incident_id and observations; this is the diagnosis input. |
| Prediction | Exact output fields, category, evidence IDs, explanation, recommendations, and uncertainty. |
| PredictionRecord | Raw response, parsed prediction or errors, run metadata, and timing. |
| RunManifest | Backend/source or model revision, tokenizer/prompt/settings, input checksum, and environment. |

`Incident.to_prompt_input()` is an explicit field allowlist. Ground-truth fields do not enter either predictor. Pydantic rejects extra fields and incorrect types; incident validation checks observation-ID uniqueness and exact gold excerpts. Prediction reference validation separately checks the incident ID and cited observation IDs.

## 3. Rules algorithm

[rules.predict()](src/logmind/rules.py) performs three steps.

**Select the diagnostic scope.** `selected_observations()` looks for metadata whose source identifies target selection. It uses the selected container and integer attempt when supplied, excluding other containers/attempts. Without an explicit selection it can infer a unique container. Multiple containers or conflicting selections cause abstention. Historical observations are excluded when no attempt is selected; metadata without an attempt cannot provide complete temporal disambiguation.

**Collect supported candidate categories.** The rules inspect observation kinds and selected structured fields/text:

| Category | Trigger |
| --- | --- |
| oom_killed | Termination reason OOMKilled, in structured data or explicit termination text. Exit 137 alone is insufficient. |
| scheduling_failure | Event reason FailedScheduling. |
| image_pull_failure | Event text explicitly reporting failure to pull an image. |
| probe_failure | Event text reporting a readiness/liveness/startup probe failure or error. |
| missing_config | Event names a ConfigMap/Secret and an absent object/key. |
| container_crash | Nonzero termination plus an application log matching fatal/unhandled exception, missing-module, or SIGSEGV signals. |

Probe/OOM evidence suppresses the generic application-crash rule so a nonzero exit does not replace a supported primary cause with its termination symptom. Other independently matched causes are not resolved by an arbitrary priority list. A missing-config match combined with optional=true metadata also causes conservative abstention; this is a simple conflict check, not full Kubernetes resource-reference resolution.

**Decide and explain.** Exactly one candidate category, without target ambiguity, produces that category. Zero candidates, multiple candidates, or contradictory scope produce insufficient_evidence and uncertain=true. Matched evidence IDs are deduplicated and sorted. The response uses a fixed conservative root-cause sentence and read-only check; the explanation quotes up to three supporting observations. Abstention uses the first three observations by ID as context, which is deterministic but not a sophisticated explanation selector.

This is pattern matching, not training, causal simulation, or a complete Kubernetes reasoner. Generic explanations can be less specific than the snapshot. Unknown phrasing and subtle temporal/resource relationships remain limitations.

## 4. Rules execution flow

`make rules` → [cli.predict_rules()](src/logmind/cli.py) → [pipeline.run_rules()](src/logmind/pipeline.py):

1. Verify the frozen release and read the requested split.
2. Hash the rules source and input JSONL; construct RunManifest.
3. Convert each Incident to PromptInput, call `rules.predict()`, and serialize its response.
4. Parse/validate that response into PredictionRecord and record elapsed time.
5. Write raw records, valid-only convenience predictions, source/config metadata, metrics, and a review worksheet into a new run directory.

The rules baseline works on CPU without model dependencies or cluster access. The default split is validation; test evaluation requires selecting test explicitly.

## 5. Local-model execution flow

`make model` → [cli.predict_model()](src/logmind/cli.py) → [model_pipeline.run_model()](src/logmind/model_pipeline.py):

1. Verify the frozen release and validate the strict ModelConfig.
2. [local_model.LocalModel](src/logmind/local_model.py) loads the exact cached model/tokenizer commits, using native Transformers code with remote code disabled.
3. [prompts.messages()](src/logmind/prompts.py) supplies a fixed zero-shot system instruction and the complete PromptInput JSON.
4. Apply the tokenizer chat template with thinking disabled; count tokens and reject over-limit inputs without truncation.
5. Generate greedily in BF16 on CUDA using SDPA and the fixed seed/thread/output limits. No adapter or quantization is used.
6. Decode the response, preserve it verbatim as text, and pass it through the shared parser. There is no Markdown stripping, JSON repair, or rules fallback.
7. Save every record and token/timing/memory measurement. Inference failures retain an empty/failed response and error metadata rather than silently removing a case.

`make download-model` obtains the pinned public files first. Actual inference uses local cached files. Optional Torch/Transformers imports are deferred so CPU commands remain usable without the model extra.

## 6. Parsing and evaluation

[evaluation.parse_response()](src/logmind/evaluation.py) distinguishes JSON parse errors, strict prediction-schema errors, and incident/evidence-reference errors. Original raw text is always retained. A raw response containing Markdown fences fails JSON validation even if valid JSON appears inside those fences.

[pipeline.evaluate_files()](src/logmind/pipeline.py) checks the dataset checksum and loads authoritative records.jsonl. `assess()` reparses raw_response instead of trusting stored parsed fields. Unknown/duplicate incident IDs and mixed run/configuration metadata are artifact errors. Missing outputs remain part of the denominator.

`evaluate()` computes:

- Accuracy over every incident; invalid or missing predictions are incorrect.
- Accuracy restricted to answerable cases.
- Per-class support, precision, recall, F1, and a confusion matrix with an invalid column.
- Macro-F1 as the mean of the six answerable-class F1 values, including zeros for undefined/absent classes.
- Separate full-N parse, schema, and reference-validity rates.
- Abstention behavior, including missing-diagnostic versus target-ambiguity groups.

For each class, `F1 = 2 × TP / (gold support + predicted support)`; undefined values become zero. Abstaining on an answerable case is a false negative for its gold class. Predicting a class on a gold insufficient-evidence case creates a false positive for that class.

Use `records.jsonl` for evaluation. `predictions.jsonl` contains only parsed predictions and would hide failures if treated as the denominator.

## 7. Factual review and benchmarking

Automatic flags are narrow: unknown evidence IDs, explicitly quoted unobserved resource names, and explicit numeric exit/restart contradictions. They do not establish whether every claim is supported.

`prepare_review()` selects the preregistered deterministic class/invalid/abstention sample. [review.py](src/logmind/review.py) validates completed ratings against unchanged original sample facts and computes unsupported-claim numerator/denominator. The published Phase 0 reviews identify Codex as a single agent reviewer; they are not independent human reviews.

[benchmark.py](src/logmind/benchmark.py) selects the same seven hash-chosen held-out inputs for both backends. [benchmark_worker.py](src/logmind/benchmark_worker.py) executes three cold repetitions per case in separate processes, then one discarded warm-up and three complete warmed repetitions. Reports preserve raw measurements and compute median/p95 latency, tokens/throughput, CPU RSS, and CUDA allocated/reserved peaks. These seven cases contain no long variant; full-test memory maxima are reported separately.

See [Phase 0 results](experiments/PHASE0_REPORT.md) and [reproduction commands](experiments/PHASE0_REPRODUCE.md). The rules' 100% and model's 50% accuracy describe this small synthetic test set, not production reliability.


## 8. Train-only adapter memory pilot

`logmind training-memory-pilot --output <new-directory>` calls
`training_pilot.run_pilot`. It verifies frozen v1, captures source/dependency/input
bytes, then reads only train incidents to build strict JSON supervision. The
existing `prompts.messages` builder receives only `PromptInput`; gold category,
root cause, excerpts and expected checks appear only in the supervised answer.

`encode_example` preserves the complete inference chat prefix and appends answer
tokens plus EOS. All 50 train lengths are audited before selecting the longest
total sequence. No truncation or context selection occurs. `assistant_loss` uses
Qwen's position-selective output head for answer predictions and computes shifted
cross entropy; the complete prompt still participates in attention. A small actual
Qwen3 test verifies loss/gradient equivalence with full-logit prompt masking.

PEFT freezes the base model and adds rank-8 LoRA to attention/MLP projections.
Non-reentrant gradient checkpointing, batch 1 and accumulation 4 feed three AdamW
steps on the same longest row. Each step saves loss, gradient norm, elapsed time
and memory peaks; failures retain their stage/error and partial results. Finite
gradients and a positive finite adapter delta verify that updates occurred. The
headroom threshold selects measured BF16 LoRA feasibility, and no adapter is saved.
See [protocol](experiments/PHASE2_MEMORY_PROTOCOL.md) and
[results](experiments/PHASE2_MEMORY_REPORT.md). Full training and validation/test
evaluation are separate later steps.


## 9. Train supervision audit and scientific plan

`training_targets.target_v2` preserves every original supervised field except the
explanation's duplicated root-cause sentence. All literal evidence excerpts remain.
`encode_train` uses the same full input prefix and rejects answers above 512 tokens
including EOS or sequences above 8192; it never truncates. `audit_targets` reads
only train for target construction/tokenization and emits exact targets plus an
unfilled review worksheet. `summarize_target_reviews` requires all 50 unchanged
targets/contexts and explicit factual/read-only approvals with reviewer notes.

`training_plan.create_plan` verifies the externally pinned completed review/archive
and frozen dataset, then writes an exclusive scientific-plan JSON with preparation
source/dependency/protocol hashes and fixed training/selection/evaluation settings.
`verify_plan` rejects changed pins, settings or benchmark IDs. `select_checkpoint`
requires full-denominator results for epochs 1, 2 and 3, then selects greatest
validation correct count, greatest valid output count and earliest epoch.

The plan does not run gradients or inference. Its next implementation step must
lock the complete training runner's execution sources before gradients and the
selected adapter's checksum before final test. See the
[training protocol](experiments/PHASE2_TRAINING_PROTOCOL.md).


## 10. Locked train/validation execution

`training_runner.create_execution_lock` verifies the published scientific plan and
approved target archive, then pins every package Python source, the Makefile,
training tests/fixture, preparation dependencies and actual installed runtime
versions. `prepare_training` checks these pins before copying train/validation,
the approved target token IDs, fixed train warmup and a writable reproduction
snapshot. Workers verify the same inputs and loaded source path before weights
are loaded, and exclusive stage markers prevent accidental reentry.

The orchestrator runs a fresh base validation process first, then one training
process whose optimizer remains alive across all three epochs. The training
worker regenerates every approved train target/token ID before adding adapters.
`epoch_groups` shuffles each epoch deterministically; `train_group` averages by
actual group size, verifies adapter-only optimization and finite gradients/updates,
and records each loss before backward so failed partial groups remain inspectable.

After each epoch, `save_checkpoint` writes only adapter safetensors, checks saved
tensors against RAM and seals the adapter/config/manifest with an external index
pin. Validation uses the current adapter, verified equal to the saved checkpoint,
with eval mode and preserved Python/NumPy/Torch RNG. Cache is enabled for
generation; optimizer state remains retained and its presence is disclosed in
validation telemetry. These timings are not the final isolated inference benchmark.

After all epochs, the parent verifies checkpoints, recomputes validation metrics
from raw outputs and calls the locked selector. `selection.json` binds the chosen
checkpoint inventory and validation decision to the execution/scientific locks.
It is explicitly pending a separate final-test execution lock. The runner has no
test mode, does not overwrite outputs and preserves failures without resuming.
