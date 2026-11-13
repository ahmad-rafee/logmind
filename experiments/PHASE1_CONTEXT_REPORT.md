# Phase 1, step 2: context selector implementation

Completed 2026-11-13. `context-v1` is implemented in
[src/logmind/context_selection.py](../src/logmind/context_selection.py).
The [protocol](PHASE1_CONTEXT_PROTOCOL.md) fixes a deterministic policy that
consumes `PromptInput` only and saves every keep/drop decision.

It keeps metadata/status/termination anchors, generic warning/error signals,
structured diagnostic logs, event/log stream boundaries and two nearby same-stream
records per signal. It preserves original IDs, text, details and order, retains
conflicting/historical evidence, and falls back to the full input when no anchors
or signals exist. There is no diagnosis-based filtering, text truncation or token
budget. Numeric memory samples and stdout context were protected after the initial
keyword-only train audit exposed their loss; no test labels were used for tuning.

## What the audits show

| Split | Cases / scenarios | Observations retained | Gold excerpts retained | Changed cases |
| --- | ---: | ---: | ---: | ---: |
| Train | 50 / 14 | 668 / 668 | 166 / 166 | 0 |
| Validation | 50 / 14 | 659 / 659 | 166 / 166 | 0 |

**This conservative policy gives no compression benefit on current train/validation
inputs.** Most long-input distractors are metadata, which the agreed first version
preserves, and diagnostic streams are sparse. Full and selected message hashes
match exactly within each format for all 100 audited inputs. A new 200-prediction
quality run would therefore repeat the same inputs. No new frozen-corpus accuracy,
hallucination-rate or latency-benchmark improvement is claimed.

The selector can remove routine interior observations when longer log streams are
present. A separate GPU integration probe used the lowest-ID train input plus
eight clearly labeled routine log observations in a separate stream. It retained
the boundaries and dropped six interior records, reducing actual model input from
**3,535 to 3,307 tokens**. Both calls completed without inference errors and their
raw responses passed schema/reference validation. This augmented input is not a
frozen example, quality evaluation, factual review or repeated timing benchmark.
The exact inputs, decisions, messages, raw records, telemetry and source snapshots
are retained under [probe/](reports/phase1-context-v1/probe/).

## Pipeline integration

`phase1-context-v1.json` defines four arms: original/grouped full input and
original/grouped selected input, with identical system instructions and pinned
model/decoding configuration. The runner rotates the starting arm per incident.
Runtime parsing validates evidence IDs against the selected context, and offline
raw-response evaluation uses the matching per-arm `inputs.jsonl` and checksum.
A reference to a dropped observation is invalid even if the observation exists in
the original incident. The original gold category stays unchanged. Only available
gold excerpts enter per-arm review context; original full gold remains separately
available and is always the retention denominator. Selection time enters the
selected-arm elapsed time and is recorded separately.

The previous two-arm format command remains available. Existing Phase 0 and
format-comparison archives are untouched. Final configuration selection, factual
review and locked test confirmation remain open. Any later compression policy
that removes metadata or relaxes boundary retention needs its own version and
train/validation checks. Prior Phase 0/UI test visibility still applies.

## Commands and verification

```bash
make context-audit CONTEXT_AUDIT_DIR=experiments/runs/my-context-audit
make context-smoke CONTEXT_PROBE_DIR=experiments/runs/my-context-probe
# Available for the later full measurement step:
make context-run CONTEXT_RUN_DIR=experiments/runs/my-context-validation
(cd experiments/reports/phase1-context-v1 && sha256sum --check SHA256SUMS)
```

The audit is CPU-only; the GPU probe/run use the existing cached optional model
runtime. Existing output paths are refused. Test inference and validation smoke
subsampling remain rejected by development commands.

Validation: **263 tests passed**, Ruff lint/format checks and source/wheel builds
passed. Tests exercise real dropping, numeric diagnostics, stream boundaries,
container/attempt/source isolation, preserved ambiguity, fallback, gold isolation,
dropped-reference rejection during generation/re-evaluation, and a four-arm
full-N runner with rotated ordering and correct per-arm hashes. The audit ran in
a core-only environment without Torch or FastAPI. The real GPU integration probe
verified reduced tokens. All seven Phase 0 source/configuration pins and both
previous archive inventories verified unchanged; frozen data integrity passed.

[Archived evidence](reports/phase1-context-v1/) has 61 checksummed files.
Plans capture source hashes before inference; dependency/protocol packaging copies
were added after verification. SHA256SUMS SHA-256 pin:

```text
7d1b04bb4d89ff9a33f20ed0ac08ef5f4b47523a5c86d1c20db49bb2d018b447
```
