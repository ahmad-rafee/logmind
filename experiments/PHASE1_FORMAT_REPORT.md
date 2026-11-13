# Phase 1, step 1: presentation comparison

Completed 2026-11-13. This is the first Phase 1 development experiment; context
selection and the final Phase 1 evaluation remain pending. The fixed
[protocol](PHASE1_PROTOCOL.md) compares the original full JSON observation array
with all observations grouped by kind. Both use identical system instructions,
Qwen3-1.7B revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`, original pinned
BF16 CUDA runtime, greedy decoding, seed 42, and the same 50 validation incidents
across 14 scenarios. No newly generated test predictions were used.

## Measured results

| Presentation | Category accuracy | Six-class macro-F1 | Valid outputs | Abstentions | Input tokens min / median / max | Warm seconds median / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| zero-shot-v1 | 17/50 (34%) | 0.3656 | 36/50 | 0/50 | 363 / 1307.5 / 4179 | 9.819 / 13.158 |
| grouped-evidence-v1 | 18/50 (36%) | 0.4333 | 33/50 | 0/50 | 379 / 1301.5 / 3966 | 10.303 / 15.682 |

Grouping added one correct case, while validity fell from 72% to 66% and median
warm latency increased in this pass. These tradeoffs do not establish a clear
overall improvement. Neither arm produced a valid abstention.

All 50 responses per arm remain in the denominator; invalid responses count as
incorrect. Each arm retained **659/659 observations and 166/166 gold excerpts**
in the offline input audit. Retention establishes supplied evidence coverage,
not whether generated claims are supported. Per-class supports/confusion,
JSON/schema/reference validity, automatic flags, raw responses, memory and
telemetry are in the [archived comparison](reports/phase1-format-v1/comparison.json).

The paired correctness counts are 11 both correct,
6 reference-only correct,
7 grouped-only correct, and
26 both incorrect. These are descriptive counts on
correlated synthetic variants, with no inferential significance claim.
Grouping changes representation and cross-kind order together.

Reviewed hallucination rates remain **null** in both arms. The archived review
worksheets are unfilled; automatic flags cannot substitute for a factual review.
No final prompt/context configuration is selected by this first comparison.
The next step is a context selector retaining termination reasons, warnings,
errors, and nearby context, compared against these full-information controls.

## Runtime and failure provenance

One shared loaded model, one discarded train warmup per arm, and alternating
per-incident order (25 first positions per arm) preceded the single paired warm
pass. Model load took 5.477 seconds, reported
separately from the table. Timing includes assembly, generation, parsing and
instrumentation. This is not a repeated cold/warm benchmark or a statistical
speedup claim. Peak memory and actual generated-token counts remain in telemetry.
Measured inference errors: 0.

An initial attempt stopped after 42 saved predictions when a wrong-incident
response triggered an overly strict envelope validator. That attempted response
was not saved. The envelope now permits the mismatched parsed response only with
reference errors. The unchanged evaluator reparses raw text and counts such an
answer invalid; it is never repaired or dropped. A regression test verifies this
behavior. Both arms restarted from the beginning after the fix, with unchanged
prompts, generation settings and scoring. The entire partial attempt is preserved
under [attempts/](reports/phase1-format-v1/attempts/); none of its records enter
the completed comparison or its timings.

## Reproduction and integrity

Install the locked optional model runtime and cache the original pinned model
as described in [PHASE0_REPRODUCE.md](PHASE0_REPRODUCE.md). From this repository:

```bash
make phase1-audit PHASE1_AUDIT_DIR=experiments/runs/my-phase1-audit
make phase1-run PHASE1_RUN_DIR=experiments/runs/my-phase1-validation
# CPU-only recomputation from the authoritative raw envelopes:
uv run --locked logmind evaluate experiments/reports/phase1-format-v1/inputs.jsonl \
  experiments/reports/phase1-format-v1/zero-shot-v1/records.jsonl \
  --output experiments/runs/phase1-reference-recomputed.json
uv run --locked logmind evaluate experiments/reports/phase1-format-v1/inputs.jsonl \
  experiments/reports/phase1-format-v1/grouped-evidence-v1/records.jsonl \
  --output experiments/runs/phase1-grouped-recomputed.json
# Verify the new archive separately from Phase 0:
(cd experiments/reports/phase1-format-v1 && sha256sum --check SHA256SUMS)
```

The new archive contains 74 checksummed files, including the complete
successful run and failed-attempt provenance. Original nine source snapshots,
input bytes, message representations and configuration pins were saved before
inference. Dependency files, supplemental sources and the amended protocol were
copied during packaging after inference, as recorded in packaging-provenance.json.
Archive inventory SHA-256 pin:

```text
9c47cda99c8956f6406674cd18dad96265b59ed899ba8fccb1428ecd9df97a0b
```

The frozen dataset, all 217 Phase 0 archived artifacts and all seven fixed
Phase 0 source/configuration hashes still verify unchanged. Phase 0 reports and
the UI have already exposed test cases; future confirmation must disclose that
prior visibility and fix configurations before any new test inference.

Validation: 248 tests passed, Ruff lint/format checks passed, wheel/source builds
succeeded, the CPU-only audit ran without Torch or FastAPI, both archived metrics
recomputed exactly, and archive inventory checksums verified.
