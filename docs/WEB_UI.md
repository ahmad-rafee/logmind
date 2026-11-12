# Local web workbench

Phase pre-1 adds a local browser interface around LogMind. The workspace overview
and incident browser are implemented, including JSON/JSONL import, grouped evidence,
and a separate gold-label view. Diagnosis, comparison, and review remain subsequent
roadmap steps; the navigation labels those workflows as coming next.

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

To keep the optional GPU runtime installed too:

```bash
uv sync --locked --extra web --extra model --group web-test
uv run --locked --extra web --extra model logmind-web
```

As with other uv commands, a sync/run requesting only one extra can remove another
extra from the environment. Startup checks installed package metadata, without
importing Torch or loading weights. An installed runtime is **not** a claim that
CUDA or the pinned model cache is ready. Model setup and downloads remain the
existing explicit commands until the diagnosis step is implemented.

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

This milestone excludes live-cluster connections, repair execution, hosted
deployment, user accounts, operational monitoring, and new model/prompt experiments.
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

![Incident browser with grouped evidence](screenshots/incident-browser.png)

## Code and service boundary

| Location | Responsibility |
| --- | --- |
| `src/logmind/web/server.py` | Optional entry point and loopback-only server settings. |
| `src/logmind/web/app.py` | HTTP routes, response headers, and packaged assets. |
| `src/logmind/web/service.py` | Read-only workspace adapter to existing core functions. |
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

The browser already reuses `Incident`/`PromptInput`, `Incident.to_prompt_input`,
`read_incidents`, `read_jsonl`, and `verify_frozen`.
Subsequent API adapters will reuse `rules.predict`, `LocalModel.predict`, `parse_response`,
`evaluate_files`, `summarize_reviews`, and `verify_frozen`. The UI will not duplicate
diagnosis, parsing, factual review validation, or scoring logic. Only `PromptInput`
may cross the predictor boundary; gold fields remain a separate evaluation resource.

Long-running model work will execute outside request handlers in one managed worker
at a time, with polling and explicit cancellation. New runs/reviews will go into
`experiments/runs/`, never frozen data or published evidence. Completed records must
remain exportable after cancellation. The adapter must preserve raw authoritative
records and distinguish invalid output, abstention, and execution failure.

The browser reads frozen data and submits bounded validation requests; it does not
run predictors yet. Cross-origin import requests are rejected. Real workplace
snapshots require authorization and redaction before import;
do not paste cluster credentials, secrets, or unapproved operational data.

Phase 0 snapshots and checksum inventories remain unchanged. Dataset verification
does not verify the experiment archive; the comparison step must independently
verify its published index pin before calling results the published baseline.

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

These checks cover the overview and incident browser. The roadmap's full
diagnosis/comparison/review browser-flow and handoff checklist remains open.
