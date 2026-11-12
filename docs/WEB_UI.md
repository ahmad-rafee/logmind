# Local web workbench

Phase pre-1 adds a local browser interface around LogMind. The first implementation
step provides the application shell, workspace status, and verified dataset counts.
Incident input, diagnosis, comparison, and review are subsequent roadmap steps;
the shell labels those workflows as in development.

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

Subsequent API adapters will reuse `Incident`/`PromptInput`,
`Incident.to_prompt_input`, `rules.predict`, `LocalModel.predict`, `parse_response`,
`evaluate_files`, `summarize_reviews`, and `verify_frozen`. The UI will not duplicate
diagnosis, parsing, factual review validation, or scoring logic. Only `PromptInput`
may cross the predictor boundary; gold fields remain a separate evaluation resource.

Long-running model work will execute outside request handlers in one managed worker
at a time, with polling and explicit cancellation. New runs/reviews will go into
`experiments/runs/`, never frozen data or published evidence. Completed records must
remain exportable after cancellation. The adapter must preserve raw authoritative
records and distinguish invalid output, abstention, and execution failure.

The shell currently makes read-only requests. Future imports must have a bounded
request body, use existing strict schemas, and render all evidence/raw responses as
text. Real workplace snapshots require authorization and redaction before import;
do not paste cluster credentials, secrets, or unapproved operational data.

Phase 0 snapshots and checksum inventories remain unchanged. Dataset verification
does not verify the experiment archive; the comparison step must independently
verify its published index pin before calling results the published baseline.

## First-step verification

The initial shell was checked in headless Chromium at 1440px and 390px widths:
verified counts, refresh, integrity disclosure, no horizontal overflow, dataset
checksum failure, and a failed API request. No browser script errors occurred.
The screenshot above records the desktop result. HTTP tests cover the shell and
assets, status, verified counts, missing/tampered data, host restrictions, and
static-file isolation. The full suite passes with the web extra; a separate
core-only locked environment also validates the example incident with FastAPI and
Torch absent. Wheel and source builds include the static assets.

These checks cover the foundation only. The roadmap's full browser-flow and
handoff checklist remains open until the later workflows are implemented.
