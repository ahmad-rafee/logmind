# Local web workbench

Current default: **LoRA v2 · structured JSON · abstention trained**. The original
epoch-2 adapter and its raw/structured modes remain available. See
[abstention-trained v2](#abstention-trained-v2-backend) for the latest model and
[matched research results](../experiments/ABSTENTION_V2_REPORT.md) for its limits.

Phase pre-1 adds a local browser interface around LogMind. The workspace overview
and incident browser are implemented, including JSON/JSONL import, grouped evidence,
and a separate gold-label view. The diagnosis workspace runs independent rules or
pinned-model jobs with cancellation, citations, telemetry, and saved exports.
Comparison and review present the pinned Phase 0 archive and editable rating
worksheets. Phase pre-1 is complete; [verification and handoff](WEB_UI_HANDOFF.md)
records the final acceptance results and supported scope.

## Stack decision

Use **FastAPI + Uvicorn**, serving semantic HTML, plain CSS, and browser JavaScript
from the same origin. There is no frontend build tool, Node runtime, CDN, external
font, database, or hosted service. These dependencies live in the optional `web`
extra; CPU CLI usage retains its current dependency set. The optional `web-test`
dependency group adds HTTPX for API tests.

This small workbench needs forms, readable evidence, polling, and artifact downloads.
A separate frontend framework would add a second toolchain before those needs
justify it. FastAPI provides a Python HTTP boundary compatible with the project's
Pydantic contracts. Assets are packaged with the Python application using
[FastAPI's static files support](https://fastapi.tiangolo.com/tutorial/static-files/).
Uvicorn runs with one worker on `127.0.0.1`, consistent with its documented
[host and worker settings](https://uvicorn.dev/settings/).

## Start and verify

From this checkout:

```bash
make web-setup
make web
# Open http://127.0.0.1:8000
make web-check
```

Use `make web WEB_PORT=8001` to choose a different port. Stop with Ctrl-C.
Equivalent startup: `uv run --locked --extra web logmind-web`.
For an installed wheel, pass `--project /absolute/path/to/logmind` to select the
checkout containing the frozen data. Assets are loaded from the installed package,
not the working directory. A missing or changed dataset displays an error while
the shell and CPU runtime status remain available.

For the optional GPU model, explicitly cache its pinned weights and retain both extras:

```bash
make download-model
make web-model
```

As with other uv commands, a sync/run requesting only one extra can remove another
extra from the environment. Startup checks installed package metadata, without
importing Torch or loading weights. An installed runtime is **not** a claim that
CUDA is ready. The diagnosis workspace checks cached model/tokenizer files,
including all weight shards, without importing Torch. The device is checked only
when a model worker loads. Inference is cache-only and never downloads weights.
The worker lock uses POSIX file descriptors: this implementation is verified on
Linux/WSL. It is not a native Windows server implementation.

## Screen layout and scope

The desktop shell uses a left navigation rail, a workspace header, and a responsive
main area. Narrow screens stack panels; keyboard users can skip navigation and
reach every action. Current overview panels show live workspace status, verified
dataset counts, baseline runtime information, and the planned workflow.

The MVP has four workflows:

1. **Incident browser:** train/validation by default, explicit test selection,
   validated JSON/JSONL import, grouped observations, and a separate gold view.
2. **Diagnosis workspace:** independent rules/model submissions, progress and
   cancellation, evidence links, raw/error/telemetry inspection, and run export.
3. **Comparison:** matching incident outputs, full-N metrics and separately labeled
   repeated benchmark results from the verified Phase 0 archive.
4. **Review worksheet:** edit only permitted ratings and reviewer fields, validate
   the unchanged preregistered sample, and export a new artifact.

The post-Phase 2 showcase adds the selected trained adapter and opt-in live
snapshots, described below. Repair execution, hosted deployment, user accounts,
and continuous operational monitoring remain outside the workbench scope.
The server deliberately has no external-host startup option or CORS configuration.
Remote deployment would require a separate design.

![Initial desktop workspace overview](screenshots/workspace-overview.png)

## Browse and import walkthrough

1. Start the server, then open **Incidents** in the navigation (or `/#incidents`).
   The browser starts on **validation**, without selecting a case or revealing gold
   labels. Train is another development split; choosing test explicitly shows a
   held-out-use notice.
2. Filter by scenario or variant, then select a case. Evidence appears in status,
   termination, event, log, and metadata sections. Every observation retains its
   original ID, full text, and expandable structured details. Container/attempt
   chips help distinguish scope. Grouping changes presentation order only.
3. Open **Raw predictor input** to inspect the exact evidence-only allowlist.
   **Evaluation view** separately loads the gold category, cause, excerpts, and
   expected checks. Gold-category filtering is also a separate evaluation
   disclosure; closing it clears that filter so it cannot silently hide cases.
4. Open **Import JSON or JSONL**. Choose **Incident** for existing labeled dataset
   objects or **PromptInput** for evidence-only snapshots. Upload a file and choose
   **Validate file**, or paste data and choose **Validate pasted data**. A single
   JSON object may be pretty-printed; JSONL requires one complete object per line.
   JSON arrays are not accepted. The panel contains an evidence-only example.
5. Successful validation switches to **Supplied incidents**. Select a record to
   inspect it. Evidence-only records have no invented split or gold labels. Failed
   validation explains the schema field/JSONL line and preserves the prior
   collection. Switch the collection selector to return to frozen browsing.

Imports have a server-enforced **1 MiB / 200-record** limit, even without a
Content-Length header. Labeled imports also check gold references, duplicate IDs,
and scenario split isolation using the same readers as the CLI. Evidence-only
imports enforce unique incident/observation IDs and the strict `PromptInput`
contract. Choose one contract per import. A schema error in a single formatted JSON
object is reported against its normalized record (line 1) with the field path;
JSONL errors retain physical line numbers.

The server validates in a temporary directory and returns the result without
keeping an uploaded collection. The browser holds only the latest successful
import in tab memory; reload discards it. No imported file is copied into the
dataset or published archive, and nothing is stored in browser local storage.
Supplied evaluation labels are a distinct response field, rendered only in the
evaluation disclosure. All displayed supplied strings use text nodes, including
observation IDs, logs, details, validation errors, and gold fields.

Choosing **Run selected incident** explicitly persists that incident's evidence-only
snapshot and its inference artifacts as a new run. This is distinct from import
validation, which does not retain a collection on the server.

![Incident browser with grouped evidence](screenshots/incident-browser.png)

## Diagnosis walkthrough

1. Select a frozen or supplied incident. In **Diagnosis workspace**, choose **CPU
   rules** or **Qwen3-1.7B** and press **Run selected incident**. The request contains
   only the backend and `PromptInput`; labels and expected checks are excluded.
   Rules require no GPU/model packages. The model uses the existing config whose
   exact bytes are checked against the published Phase 0 config checksum.
2. Watch starting, loading, running, and finishing states, elapsed wall time, and
   completed/requested record counts. Browsing remains responsive. Duplicate
   submissions are disabled in the UI and rejected by the service while a worker
   is active. There is no rules fallback if model setup or inference fails.
3. Use **Cancel active run** to terminate the worker. If it ignores termination,
   it is killed after three seconds. Only fully saved records survive; an
   interrupted prediction has no manufactured answer. Atomic record snapshots
   preserve earlier completed inputs. Closing a tab does not cancel a run;
   stopping the server gracefully cancels/reaps its active worker.
4. Inspect category, root cause, uncertainty, explanation, and informational checks.
   A valid structured result is not a factual-support review or a claim of correct
   classification. Abstention, invalid output, setup failure, and inference
   failure have distinct presentations. Raw malformed responses are never
   repaired, unwrapped, or replaced with a different baseline.
5. Follow an evidence citation to focus/highlight the exact observation. Unknown
   IDs are visibly labeled nonexistent. Raw response, parse/schema/reference errors,
   timing/tokens/memory, and complete run provenance have expandable disclosures.
   Unmeasured fields are identified as unavailable; a null inference-error field
   means no inference error. The controls do not execute recommended checks.
6. Download **Authoritative records.jsonl** to retain every completed envelope,
   including invalid outputs and inference failures. **Predictions · valid only**
   omits all parse/schema/reference failures and may be empty. Inputs, manifest,
   config (model only), job/progress state, source hashes, telemetry, and worker log
   are also downloadable when present.
7. **Saved runs** opens the run's own evidence snapshot. Changing the browser
   selection hides mismatched answers/citations; **Open run evidence** restores the
   correct input. Saved outputs survive page reload and server restart. The browser
   shows the most recent 100 jobs; older UUID jobs remain available through the API.

Each submission creates `experiments/runs/web/<uuid>/`. It captures evidence-only
`inputs.jsonl`, job metadata, and available results. Source copies are in `source/`
with `source-sha256.json`. `run.json` uses the existing `RunManifest`: its dataset
checksum hashes the exact saved **PromptInput JSONL**, not a frozen `Incident`
split. Environment metadata explicitly marks `web_interactive`; these selected
runs are not a new published Phase 0 evaluation. No interactive quality metrics
are computed. The existing full-N evaluator and archived metrics remain unchanged.

Every model submission loads a fresh process/model and exits afterward. Job wall
time includes process startup, model loading, inference, and artifact work. Model
load and inference timings are separately exposed. These one-off measurements
are not the repeated cold/warm benchmark and must not be compared as such.

A shared OS file lock serializes **web workers using this checkout**; the inherited
descriptor remains held until the child exits, even if its parent server dies.
Other checkouts and CLI jobs are not coordinated by this lock. A run owned by
another still-running server can be viewed but must be cancelled from that server.
After a restart, completed worker snapshots are recovered and unfinished orphaned
jobs become interrupted; their completed records remain available. Restart does
not resume inference automatically. A loading failure may have no manifest or
response record; the saved job error, inputs, and available setup artifacts explain it.

![Diagnosis workspace preserving invalid model output and telemetry](screenshots/diagnosis-workspace.png)

## Compare the published baselines

Open **Compare** (or `/#comparison`). Before results appear, the server verifies
the external frozen-dataset pin, the published archive-index pin, and the exact
inventory and bytes of all 217 archived artifacts. Verification failures hide
published results; **Verify & refresh** retries. The displayed verification time
identifies the trusted snapshot, rather than claiming continuous filesystem monitoring.

The quality table keeps the original evaluator's **N=50** for both backends,
including invalid outputs, with six-class macro-F1, validity, and abstention.
Expand supports/confusion matrices to inspect all class counts and the invalid
column. The original evaluator's reviewed rate stays null. Separate completed
single-agent review summaries show **0/14 rules** and **9/14 model** unsupported
claims; automatic flags are explicitly not factual review. The correlated,
unweighted stratified review sample is not a production estimate or independent
human review.

Benchmark rows keep cold and warm modes separate and expose N=21 measurements
per backend/mode, seven fixed held-out inputs, three repetitions, median/p95,
memory, and token ranges. The original benchmark policy and hardware/environment
are available in a disclosure. These measurements do not replace full-test
quality, and interactive diagnosis timings do not become new benchmark results.

Choose a held-out incident to see matching rules/model records side by side.
Both cards link to the same shared observations; unknown citations remain
visible. Raw invalid responses and their original errors are preserved. A separate
gold disclosure contains the cause and expected checks. Completed per-case agent
review appears only where it exists; missing per-case review is not shown as a
zero reviewed rate. Report links download verified archived bytes. This view
performs no inference and does not change any model, prompt, score, or archive.

![Verified full-N comparison and separate reviewed rates](screenshots/comparison-workspace.png)

![Matching baseline outputs with shared evidence citations](screenshots/comparison-pair.png)

## Review worksheet walkthrough

1. Open **Review** (or `/#review`) and choose rules/model. **Blank** starts with
   unanswered ratings. **Copy published single-agent ratings** explicitly copies
   the existing agent ratings, reviewer identity/type/date, and notes; it does not
   create independent human review. Create a new worksheet or load a saved one.
2. Select one of the unchanged 14 preregistered cases. Original observations,
   prediction/raw response, validation errors, automatic flags, and gold category
   are read only. Evidence citations open/focus the exact original observation,
   including when its parent disclosure was closed.
3. Edit only factual-support rating, unsupported-claim/relevance/safety answers,
   reviewer identity/type/date, and notes. Boolean questions have an unanswered
   option; no false rating is manufactured. **Save row ratings** persists that
   row. Partial drafts are allowed but have no reviewed rate. Save or discard
   before switching cases or validating; navigation preserves unsaved form data
   in the tab. Conflicting changes from another tab return a revision conflict
   rather than overwrite newer work. **Discard edits / reload** restores the
   latest saved version.
4. **Validate complete sample & export** runs the existing `CompletedReview` and
   `summarize_reviews` checks against an exact-byte copy of the preregistered
   sample. Missing/inconsistent ratings fail validation. Even a fully populated
   copied template has no current rate until this full-sample validation succeeds.
5. Successful validation shows numerator/denominator, declared reviewer types,
   and review limitations. Download `completed.jsonl`, `summary.json`, the
   unchanged `sample.jsonl`, and `provenance.json`. Human/agent type is a reviewer
   declaration, not proof of independence. Editing any saved ratings clears the
   current summary/rate and requires a new validation.

Worksheets live in `experiments/runs/reviews/<uuid>/worksheet.json`. Only editable
ratings are stored over canonical sample facts; clients cannot replace observations,
raw outputs, flags, or sample membership. An expected revision plus a store lock
serializes updates across tabs/processes. Validating writes a new UUID directory
under `exports/`, then records its file hashes and provenance. Earlier snapshots
remain downloadable after edits; the API never overwrites them. Downloads check
the recorded hashes. Drafts and exports survive server restart. The UI lists the
most recent 100 worksheets, with older UUID worksheets available through the API.

Every comparison, worksheet, archived-report, and review-export request verifies the baseline archive and
frozen data; changed, missing, extra, or symlinked archive files block access to
published evidence. New drafts and exports never modify archived samples, original
completed reviews, source snapshots, checksum inventories, or published metrics.

![Review worksheet with original facts, permitted ratings, and a validated summary](screenshots/review-workspace.png)

## Code and service boundary

| Location | Responsibility |
| --- | --- |
| `src/logmind/web/server.py` | Optional entry point and loopback-only server settings. |
| `src/logmind/web/app.py` | HTTP routes, response headers, and packaged assets. |
| `src/logmind/web/service.py` | Read-only workspace adapter to existing core functions. |
| `src/logmind/web/jobs.py` | Strict diagnosis requests, pinned config/cache checks, locking, subprocess ownership, persistence, and cancellation. |
| `src/logmind/web/worker.py` | Independent core predictor adapter, source snapshots, manifests, and atomic progress/record/telemetry writes. |
| `src/logmind/web/comparison.py` | Pinned archive snapshots, matching records, strict rating patches, revision locking, and core-validated review exports. |
| `src/logmind/web/static/` | Presentation, interaction, and escaped text rendering. |

Implemented API:

| Route | Behavior |
| --- | --- |
| `GET /` | Workbench HTML shell. |
| `GET /assets/{path}` | Files from the packaged static directory only. |
| `GET /api/status` | Version, independent CPU availability, and installed optional runtime packages. |
| `GET /api/dataset` | Dataset counts only after `verify_frozen` succeeds against the published v1 pin; otherwise an explicit unavailable result. |
| `GET /api/incidents` | Verified frozen metadata list; validation default; split/scenario/variant/category filters and separate evaluation facets. |
| `GET /api/incidents/{id}` | Selected-split context and evidence-only `PromptInput`; no gold fields. |
| `GET /api/incidents/{id}/gold` | Separate evaluation-label resource for the selected incident/split. |
| `POST /api/import/validate?contract=incident\|input` | Size-bounded raw JSON/JSONL body; validates with core readers, returns separate context/input/evaluation fields, retains no collection on the server. |
| `GET /api/diagnosis/status` | Active worker ID and model runtime/pinned-cache availability; no Torch import or downloads. |
| `POST /api/diagnosis/jobs` | New run from a strict backend plus 1–200 unique `PromptInput` objects; 1 MiB streamed request limit; rejects overlap with HTTP 409. UI submits only the selected input. |
| `GET /api/diagnosis/jobs` | Most recent 100 saved job metadata entries. |
| `GET /api/diagnosis/jobs/{uuid}` | State, inputs, raw records, telemetry, and available export names. |
| `POST /api/diagnosis/jobs/{uuid}/cancel` | Stop the owned worker; preserves completed snapshots. |
| `GET /api/diagnosis/jobs/{uuid}/export/{name}` | Allowlisted artifact or derived valid-only predictions; no arbitrary filesystem paths. |
| `GET /api/comparison/phase0` | Verified original evaluator/review/benchmark/hardware data and integrity pins. |
| `GET /api/comparison/incidents` | All 50 archived held-out case summaries, separate from development browsing. |
| `GET /api/comparison/incidents/{id}` | Same-incident independent records, shared evidence, gold disclosure data, and available completed agent review. |
| `GET /api/comparison/reports/{name}` | Allowlisted original report bytes after full verification. |
| `GET /api/reviews` | Recent worksheet metadata; baseline must pass verification. |
| `POST /api/reviews` | New rules/model worksheet, blank or explicitly copied published-agent ratings. |
| `GET /api/reviews/{uuid}` | Canonical original facts plus saved rating overlay; null rate until fully validated. |
| `PATCH /api/reviews/{uuid}` | Expected revision and rating-only updates; rejects sample outsiders, extra fields, and stale revisions. |
| `POST /api/reviews/{uuid}/validate` | Existing full-sample validation; creates a new export instead of rewriting a previous artifact. |
| `GET /api/reviews/{uuid}/exports/{export_uuid}/{name}` | Allowlisted completed/sample/summary/provenance artifact with checksum verification. |

The browser already reuses `Incident`/`PromptInput`, `Incident.to_prompt_input`,
`read_incidents`, `read_jsonl`, and `verify_frozen`.
The worker reuses `rules.predict`, `LocalModel.predict`, `model_run_manifest`, and
`parse_response`. Comparison renders existing archived evaluator outputs, and
review validation calls `CompletedReview`/`summarize_reviews`. The UI does not duplicate
diagnosis, parsing, factual review validation, or scoring logic. Only `PromptInput`
may cross the predictor boundary; gold fields remain a separate evaluation resource.

Long-running work uses a managed subprocess with polling and explicit cancellation.
New runs go into `experiments/runs/`, leaving frozen/published evidence untouched.
Completed records remain exportable after cancellation.

Cross-origin import, diagnosis, cancellation, and review mutations are rejected. Real workplace
snapshots require authorization and redaction before import;
do not paste cluster credentials, secrets, or unapproved operational data.

Phase 0 snapshots and checksum inventories remain unchanged. Comparison/review
independently verifies the archive-index pin and full inventory in addition to
the frozen-data pin before presenting results as the published baseline.

## Verification so far

The initial shell was checked in headless Chromium at 1440px and 390px widths:
verified counts, refresh, integrity disclosure, no horizontal overflow, dataset
checksum failure, and a failed API request. No browser script errors occurred.
The screenshot above records the desktop result. HTTP tests cover the shell and
assets, status, verified counts, missing/tampered data, host restrictions, and
static-file isolation. The full suite passes with the web extra; a separate
core-only locked environment also validates the example incident with FastAPI and
Torch absent. Wheel and source builds include the static assets.

The incident step additionally passed Chromium flows for combined filters and
empty results; explicit test/train selection; lazy gold loading; file and pasted
imports; malformed JSONL line reporting; evidence-only input; literal HTML-like
content; long variants and unbroken log lines at 390px; a failed frozen collection
request; and recovery using the supplied collection. No script errors occurred.
API tests cover these contracts, missing/changed frozen data, size/record bounds,
duplicate and split/reference validation, unknown IDs, and origin restrictions.

Diagnosis checks include actual CPU rules and pinned CUDA model inference through
Chromium, starting/loading/running/finishing states, cancellation, source switching,
downloads, reopening saved evidence, keyboard submission, and 390px layout. The
GPU smoke on validation case `config-03` used 792 input / 247 output tokens; its
fenced JSON was correctly retained as invalid output. That is integration evidence,
not a new quality result or benchmark. Fault-injected browser responses additionally
checked setup failure, inference failure, nonexistent citations, and HTML-like raw
text. A real rules abstention was also checked. No browser script errors occurred.

Worker tests run real CPU subprocesses and deterministic failure/blocking adapters:
they verify atomic partial-record preservation, cross-server locking, duplicate
rejection, graceful shutdown, forced termination, restart recovery, unchanged config
pins, model setup/inference failures, invalid/reference-error exports, and sharded
cache checks. They require no model runtime or GPU. All 16 worker tests also passed in
a fresh locked web environment with Torch and Transformers absent. Saved GPU output
was reopened after a real server restart, and a temporary status-request failure
recovered without losing the saved result.

Comparison/review Chromium checks cover full-N and benchmark tables, shared
citations, invalid output, gold disclosure, original report downloads, unanswered
drafts, partial ratings, retained agent attribution, full validation, all four
downloads, immutable earlier exports, concurrent-edit recovery, page reload, and
390px layouts. A simulated integrity failure hides published results and recovers
after a successful refresh. No inference requests or browser script errors occurred.
The browser-downloaded completed review recomputed exactly with the core validator.
API tests verify all integrity-failure modes, full denominator parity with the
existing evaluator, permitted fields only, revision serialization, inconsistent
rating rejection, exact sample bytes, and artifact preservation/checksums.
Final acceptance passed in fresh core/CPU web environments and through actual
GPU/browser flows. [WEB_UI_HANDOFF.md](WEB_UI_HANDOFF.md) gives the short walkthrough
and optional `make web-browser-setup` / `make web-browser-check` commands.
[WEB_UI_ACCEPTANCE.json](WEB_UI_ACCEPTANCE.json) retains 9-check CPU and 10-check
GPU browser results with exact runtime source fingerprints. Browser artifacts are
written under `experiments/runs/web-acceptance/` against disposable data copies;
they do not add QA worksheets/runs to the user's workbench history.

### Trained adapter showcase

The diagnosis backend selector also offers the selected Phase 2 **epoch-2 LoRA**.
Start with `uv run --locked --extra web --extra model --extra training logmind-web`.
The adapter must exist at `experiments/runs/phase2-final-v1/adapter`; it is a local
artifact, not a Git checkout dependency. Its published inventory and tensor hashes
are checked before model construction. Missing or changed weights fail the run;
there is no fallback. Base weights remain BF16; adapter weights remain FP32,
unmerged. CUDA readiness is checked when the worker loads the model.

Interactive records identify the adapter and retain its epoch and checksums.
These are unscored demonstrations, separate from archived experiments. Serving
changes may invalidate historical execution locks against the current checkout;
reproduce published experiments using their archived source snapshots.

### Live Kubernetes showcase

Enable collection explicitly; the server remains on loopback:

```bash
make web-showcase KUBE_CONFIG=~/.kube/booklet.sa-k3s.yaml KUBE_CONTEXT=default
# Or use any authorized config/context:
uv run --locked --extra web --extra model --extra training logmind-web \
  --kubeconfig /path/to/config --kube-context CONTEXT
```

Open **Incidents → Live Kubernetes**, enter the namespace, list pods, and choose
the pod and regular container. Capture a preview, review it for sensitive text,
and click **Use reviewed snapshot for diagnosis**. Select the trained LoRA backend
and run diagnosis. Citations link to the captured observations; exports retain the
exact input and model provenance. Snapshots stay in browser memory until submitted;
then the usual local job artifacts persist under `experiments/runs/web`.

The collector uses only `kubectl get pods`, `get pod`, `get events` filtered by pod
UID, and optional current-container `logs`. It never executes suggested checks,
opens an exec shell, or changes workloads. Prefer a dedicated kubeconfig with
namespace-scoped RBAC permissions: get/list pods, list events, and optionally get
pods/log. Existing credentials retain their own permissions; the collector does
not create or alter RBAC. Config/context selection is server-side only.

Each command has a 10-second API timeout and 15-second process timeout; responses
above 1 MiB are rejected. Events are limited to the latest 30 returned timestamps;
logs to 80 lines and 16,000 bytes. Each observation is capped at 16,000 characters.
Workload env, annotations, and Secret/ConfigMap values are excluded from the output.
Credential-pattern redaction is best effort, so preview review remains necessary.
Unavailable events/logs are explicit warnings. Container replacement, restart, or
state changes detected during collection reject the snapshot. Collection is not
atomic; pod events can span containers and attempts, and prior termination state
is labeled historical. No diagnostic label or gold answer is manufactured.

On 2026-11-15, the `default` context in `booklet.sa-k3s.yaml` successfully listed
`app-staging` pods and captured a running API container without logs or cluster
writes. Healthy pods demonstrate the collection pipeline; they do not establish
a failure. Use frozen incidents for a repeatable failure demonstration. Live runs
are unscored and do not change the frozen dataset or published evaluation.

### Suggested presentation sequence

1. Select the frozen test incident `case-f675c76d0733799914603359` (image-platform
   mismatch), choose the trained LoRA backend, and diagnose. The verified UI run
   identified `image_pull_failure`, citing the supplied registry/platform evidence.
2. Open Live Kubernetes, list `app-staging` pods, select a running API container,
   and capture without logs. Show the preview and explain the snapshot boundary.
3. Submit the reviewed snapshot to LoRA and inspect citations against status.
   In the verified browser run on 2026-11-15, collection and inference completed,
   but LoRA falsely reported `container_crash` for a Running, ready container with
   zero restarts. This is an unsupported diagnosis, despite valid output format.
   Present it as an observed limitation rather than a successful diagnosis.

All 320 tests passed before the final collection-scope/UI labeling changes;
the affected collector/job checks were rerun afterward. Ruff passed. Browser
verification exercised list, preview, selection, GPU inference, and rendered
results with no JavaScript errors. Screenshots and run artifacts are local under
`experiments/runs/web-showcase-check` and `experiments/runs/web`; no live snapshot
was added to the frozen dataset or archived scientific results.

If an interactive response is invalid, the UI retains it and explains whether
JSON, schema, or reference validation failed. It also highlights when generation
reached the configured output-token limit; this can leave JSON incomplete. A
subsequent live run with startup logs reached all 512 output tokens, emitted
unescaped timestamp quotes, and falsely claimed a scheduling failure for a
Running, ready pod. Increasing the output budget alone would not resolve the
syntax error or unsupported diagnosis. The measured model configuration and
strict parser remain unchanged; invalid responses are never repaired into an
accepted prediction automatically.

### Structured JSON showcase mode

For the original adapter, choose **Original LoRA · structured JSON** and click
**Run selected incident**. The current default is abstention-trained v2, documented
below. Opening a historical LoRA run recommends v2 for the next run while
preserving the saved result exactly. The original decoder remains available as
**Original LoRA · raw research decoding**.
The CPU rules and original base model remain available too.

This is a separate interactive backend (`lora-json`), not the measured Phase 2 arm.
It uses [LM Format Enforcer](https://github.com/noamgat/lm-format-enforcer) 0.11.3
with Transformers token filtering to constrain JSON syntax, required fields,
category values, the incident ID, and evidence IDs from the supplied snapshot.
Generation is limited to 2048 tokens, root cause/explanation to 240/480 characters,
and checks to three strings of at most 180 characters. Evidence citations are
limited to six. Field order and whitespace are bounded. Final strict validation
still runs; generation failures or incomplete responses remain failed records.
No response is repaired after generation. String bounds can force an explanation
to end before it is semantically complete; valid JSON is not proof of factual support.

The worker retains the exact config, decoder version, bounds, source code, adapter
provenance, and per-incident schema hash. The original pinned 512-token config,
original model runtime, training, and archived evaluation outputs are unchanged.
The web extra installs the pinned decoder; retain the model/training extras with
`make web-showcase` or the documented startup command.

On the exact saved snapshot from failed run `1da02fd9-3002-483f-8c91-7846855390c0`,
the structured run `4f18292c-88ff-47b4-8422-179393eaef7b` completed in 269 output
tokens with no parse, schema, or reference errors. It still claimed a scheduling
failure for a Running, ready pod; that claim is unsupported. This verifies the
format fix on the reported input, not diagnosis accuracy or universal validity.

Structured-mode verification: all 324 tests pass, including the decoder grammar,
job config, and historical lock checks. Historical orchestration tests now use
writable project copies with the captured preparation dependencies, retaining
real checksum verification without editing published locks. Browser checks
verified both the preserved failed result and the valid structured replacement.
Ruff, formatting, and wheel/sdist builds pass.

### Application evidence check

The diagnosis workspace now shows a separate application assessment above the
**Model proposal**. Valid JSON alone does not establish a supported failure.
For the reported running API container, the application displays **Diagnosis not
supported** and abstains from accepting the crash/scheduling claim. The original
model category, explanation, uncertainty, citations, and raw response remain intact.

The `category-evidence-v1` screen identifies the selected namespace, pod,
container, and attempt, excludes historical or mismatched observations, and checks
only cited observations for minimum category signals. It reuses the conservative
CPU category rules after normalizing supplied JSON status/events. A crash requires
matching unsuccessful termination and application-error evidence; an exit or a
startup log alone is insufficient. OOM, image-pull, probe, configuration, and
scheduling claims require their corresponding explicit signals. Current selected
container `state.running` contradicts current crash/OOM/image-pull claims, and a
Running pod contradicts a current scheduling failure. Pod phase Running alone
does not prove that a selected container is running. Missing or ambiguous targets
and missing matching signals produce **Diagnosis not supported**.

**Minimum category evidence present** is a limited mechanical screen, not factual
approval. It can miss valid failure signals or mistake ambiguous text for a signal;
it does not verify every root-cause detail, event chronology, log negation, resource
claim, or proposed check. Running and ready also do not establish overall health.
An `insufficient_evidence` model answer remains a model abstention. Invalid JSON,
schema, and references remain invalid, without application screening overriding them.

New workers save `assessments.jsonl` separately, binding each decision to input
and record hashes plus checker/rules source hashes. The API also computes the
current application assessment when opening any saved run, so historical outputs
can be screened without changing their records or adding files to old runs. The
UI labels this current check explicitly; a future checker can differ from the
saved assessment. `predictions-valid-only.jsonl` continues to export structurally
valid original predictions, including unsupported ones, and its link is labeled
**JSON/schema valid, unscreened**. Consumers must use the separate assessments;
no factual approval is implied by that convenience export.

This change adds application protection. It does not retrain LoRA, modify prompts,
or alter frozen data, published metrics, or sealed experiment artifacts. Healthy,
recovered, and misleading examples for a new training/evaluation dataset remain
separate follow-up work.

Evidence-check verification: all 347 tests pass, including the reported healthy
snapshot, positive examples for all six failure categories, historical/attempt/
container/pod/namespace mismatches, invalid outputs, and separate assessment
exports. The complete browser acceptance flow passes, and the reported saved
crash is rejected while the supported image-platform case retains its minimum
category evidence. Raw record bytes remain unchanged. Lint/format and package
builds pass; screenshots and browser evidence remain local under
`experiments/runs/web-showcase-check` and `experiments/runs/evidence-screen-browser-v1`.


### Abstention-trained v2 backend

Refresh the page and choose **LoRA v2 · structured JSON · abstention trained** for
new showcase runs. **LoRA v2 · raw research decoding** uses the original 512-token
inference configuration. Original LoRA and base/rules options stay separate.
Opening an old LoRA saved run recommends v2 for the next run; the old answer and
its version/provenance remain unchanged. The selector controls the next run.

V2 is a freshly trained epoch-3 adapter, selected on validation before a one-time
matched test. Its raw-model research result is 35/36 correct categories versus
18/36 for the original adapter on the *new* 36-view synthetic dataset. It correctly
abstained on 18/18 abstention views and detected 17/18 genuine failures. The one
invalid result copied an incident ID incorrectly and remains incorrect in the
score. Shared families, related views, and same-author review limit generalization;
these are not the original Phase 2 50-case scores or production metrics.

Serving requires the local checked mirror at
`experiments/runs/abstention-lora-v2/selected-adapter`. Its published inventory,
training provenance, and tensor hashes are verified before loading. Tensor SHA256:
`e6654f577dc7568450beff73b4d537306ff718cf0ad398fdd3324481255e53a1`.
Weights are not bundled in Git. Restore the retained epoch-3 checkpoint, then copy
its complete directory to selected-adapter; do not add files inside the inventory.
The selected scientific checkpoint and the serving mirror have identical bytes.

The live snapshot replay `d98125af-700a-4c5f-aea5-e63940b8c947` used byte-identical
inputs from the original unsupported crash run. V2 returned insufficient_evidence,
uncertain=true, and citations to current status/startup logs, with no parse/schema/
reference errors. This was an unscored interactive check after scientific testing,
not an additional test-set score or new live collection. Structured mode uses the
same previously documented decoder settings; it is distinct from the raw research
condition. The replay reached the 240-character root-cause bound and ended with a
fragment; the UI labels that observed generation limit and preserves the response.

The application screen remains active. The model still made two unsupported
absence claims in the 12-baseline supplementary review (denying supplied restart/
time-aligned diagnostics). No claim of universal factual correctness is made.
The [results report](../experiments/ABSTENTION_V2_REPORT.md) and sealed archive retain
raw outputs, attributed review, and reproducible CPU analysis. Serving integration
changes current source hashes; reproduce the scientific run from the captured
source tree rather than editing its execution lock.

V2 serving verification: 359 tests pass; the complete browser acceptance suite and
selected-backend replay/citation/provenance checks pass without JavaScript errors.
Wheel/sdist builds and lint/format pass. The replay input bytes match the original
failed run; original model records and the sealed research archive remain intact.
