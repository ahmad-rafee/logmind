# Phase pre-1 verification and handoff

Phase pre-1 is complete, verified on 2026-11-13. The local workbench supports
incident input, independent rules/model inference, evidence inspection, published
baseline comparison, and validated review export. Phase 1 remains separate.

Start from the checkout root:

```bash
make web-setup
make web
# Open http://127.0.0.1:8000
```

For the pinned GPU model, cache its weights explicitly, then start with both extras:

```bash
make download-model
make web-model
```

`make web` is the CPU path. uv commands requesting only that extra can remove
model packages; use `make web-model` to retain them. Stop the server with Ctrl-C.
The worker lock/server currently target Linux/WSL. Hosting, accounts, live-cluster
collection, and repair execution are outside this milestone.

## Short walkthrough

1. **Incidents:** start on validation, select a frozen case, or upload/paste an
   approved/redacted `Incident` or evidence-only `PromptInput` object. Imports allow
   JSON or JSONL up to 1 MiB / 200 records. Inspect grouped observations and their
   structured container/attempt details. Gold labels have a separate disclosure.
2. **Diagnosis workspace:** choose rules or the pinned model, run the selected
   input, follow citations, and inspect raw output/errors/provenance/telemetry.
   Cancel active work when needed. Download authoritative records, including
   failures, or the clearly labeled valid-only subset. Saved runs restore their
   own evidence. Recommendations are informational.
3. **Compare:** inspect the verified published N=50 results, separate N=14 agent
   review rates, and cold/warm benchmark tables. Select a held-out case for matching
   outputs and shared evidence. This evaluation view does not run inference or
   tune rules/prompts.
4. **Review:** create a blank worksheet or explicitly copy published agent ratings.
   Save permitted rating/reviewer fields, validate all 14 unchanged sample rows,
   and download completed rows, sample, summary, and provenance. Incomplete drafts
   have no reviewed rate. Edits invalidate the current summary and keep earlier
   exports available.

The detailed [workbench guide](WEB_UI.md) includes screenshots, APIs, artifact
locations, concurrency behavior, and the complete walkthrough. Run directories
under `experiments/runs/` are intentionally separate from frozen/published evidence.

## Verification evidence

[WEB_UI_ACCEPTANCE.json](WEB_UI_ACCEPTANCE.json) retains the exact runtime source
fingerprints, dependency/browser versions, check outcomes, artifact hashes, and raw
report locations for the completed browser runs. Common source hashes are stored
once; the original reports remain in their ignored run directories.

| Verification | Result |
| --- | --- |
| Fresh core-only `make check` | 181 passed, three optional web modules skipped; FastAPI/Torch absent. |
| Fresh CPU web `make web-check` | 235 passed; Torch/Transformers absent. |
| CPU browser acceptance | Nine checks passed across overview, supplied/frozen inputs, rules, citations, export, comparison, review, restart, and failure states. |
| GPU browser acceptance | Ten checks passed, including actual loading/inference/cancellation with the existing pinned config. |
| Browser/layout coverage | Headless Chromium 156.0.8078.4, Playwright 1.65.1; 1440px desktop and 390px narrow layouts, keyboard navigation, long logs, escaped HTML-like text, and no page-script errors. |
| Installed wheel | Package imported outside the source tree; packaged assets served and verified N=50 comparison loaded. Wheel/source builds passed. |
| Active Phase 0 experiment pins | All seven current locked source/config hashes still match the preregistered pins. |
| Sealed artifacts | Frozen dataset and all 217 archived files verify before/after browser checks; published pins/inventories remain unchanged. |

The GPU smoke used **one validation input**, 792 input / 247 output tokens. It
completed inference without a runtime error, and its fenced JSON remained invalid
under the existing strict parser. That tests honest output handling; it is not a
new quality result or benchmark. Review/export checks copied existing **agent**
ratings with their attribution; they do not constitute independent human review.

The API suite additionally covers reference/schema failures, partial-record
preservation, concurrent worker rejection, forced cancellation/shutdown, revision
conflicts, review-field restrictions, and changed/missing/extra/symlinked archive
artifacts. Browser acceptance uses disposable workspaces, verifies source sealed
data before and afterward, and removes its temporary server/data copies.

## Repeat the browser checks

Browser tooling is an optional development group, separate from the CPU CLI,
web runtime, and GPU runtime. Install its matching Chromium once, then run:

```bash
make web-browser-setup
make web-browser-check

# Explicitly retain model dependencies and include the live GPU checks:
make web-browser-setup WEB_MODEL=1
make web-browser-check WEB_MODEL=1
```

The setup target follows [Playwright's browser installation workflow](https://playwright.dev/python/docs/intro).
If a compatible Chromium is already installed, choose it explicitly instead:

```bash
make web-browser-check BROWSER_EXECUTABLE=/absolute/path/to/chrome
make web-browser-check WEB_MODEL=1 BROWSER_EXECUTABLE=/absolute/path/to/chrome
```

The recorded runs used that executable override. The command starts/stops its own
loopback servers on available ports; no running workbench is required. It writes
`report.json`, screenshots, downloaded run/review artifacts, and server logs under
`experiments/runs/web-acceptance/<timestamp-id>/`. Model mode requires cached
weights and CUDA; it does not download or substitute a model. Failures return a
nonzero exit and retain a failed report rather than mark acceptance complete.

For explicit paths:

```bash
uv run --locked --extra web --group web-test --group browser-test \
  python scripts/check_web_ui.py --project . --output /tmp/logmind-acceptance-new
```

The output directory must be new and cannot be inside frozen data or published
reports. The report covers synthetic-data flows and the environment listed above.
Next work is the Phase 1 prompt/context plan in [ROADMAP.md](../ROADMAP.md).
