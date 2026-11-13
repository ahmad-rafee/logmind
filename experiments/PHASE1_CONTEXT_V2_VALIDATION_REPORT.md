# Context-v2 matched validation inference and factual review

Completed 2026-11-13 under the [fixed comparison protocol](PHASE1_CONTEXT_V2_COMPARISON_PROTOCOL.md).
All four arms ran on the same 50 validation incidents / 14 scenarios with the
pinned Qwen3-1.7B revision, BF16 CUDA runtime, greedy settings, seed 42 and original
system instructions. No test inference or prompt/policy changes occurred.
The highest observed validation accuracy is 38%: `selected-v2-zero-shot-v1`.
This is a development result; the final configuration remains unlocked.

Filtering saves roughly a third of input tokens. Original JSON gained two correct
cases; grouped input had five gains and five losses, leaving accuracy unchanged.
Neither format reduced the sampled unsupported-claim count, and observed timing
does not show a consistent latency benefit. These tradeoffs support keeping the
result provisional rather than claiming established diagnostic improvement.

## Quality and sampled factual support

| Arm | Accuracy | Six-class macro-F1 | Valid outputs | Valid abstentions | Sampled unsupported factual claims |
| --- | ---: | ---: | ---: | ---: | ---: |
| zero-shot-v1 | 17/50 (34%) | 0.3656 | 36/50 | 0/50 | 3/13 |
| grouped-evidence-v1 | 18/50 (36%) | 0.4333 | 33/50 | 0/50 | 5/13 |
| selected-v2-zero-shot-v1 | 19/50 (38%) | 0.4140 | 37/50 | 0/50 | 3/13 |
| selected-v2-grouped-evidence-v1 | 18/50 (36%) | 0.4136 | 37/50 | 0/50 | 5/13 |

All 50 responses per arm remain in the denominator. JSON, schema and reference
failures count as invalid/incorrect and raw responses remain available. Accuracy
requires a valid exact category match. Full-N confusion matrices, per-class and
ambiguity supports, parse/schema/reference rates and automatic flags are in the
[raw comparison](reports/phase1-context-v2-validation/comparison.json).
Each selected arm retained **166/166 original gold excerpts**, while reducing
observations from 659 to 242. Input retention does not prove factual support.
No arm produced a valid abstention, including on the two insufficient-evidence cases.

Factual review used the existing seed-42 outcome-stratified policy, **13 cases per
arm / 52 total**, including invalid outputs. Reviewer: **Codex, one agent**, dated
2026-11-13. This is not independent human review. Every worksheet preserves the
original observations/output and passed the existing review validator. Invalid
JSON/reference syntax is distinct from unsupported cluster claims; recommendation
relevance and safety were rated separately. Sample membership can differ between
arms because invalid/abstained cases receive priority; these are not matched-case
population hallucination estimates. Correlated synthetic variants and small,
unweighted outcome-stratified samples limit interpretation.

Adjudication distinguished taxonomy/identifier/syntax failures from unsupported
cluster assertions when the prose otherwise matched supplied facts. Missing
temporal qualifications received partial support; asserted repeated restarts,
correct permissions despite a uid/mode mismatch, physical disk properties inferred
only from labels, and above-limit usage claims beyond recorded measurements were
flagged. The worksheets expose these judgment calls for subsequent human review.
Ambiguous “ensure” checks were interpreted as verification unless an explicit
mutation was requested. Relevant-check counts were 11/13, 9/13, 11/13 and 11/13
in table order; all 13 recommendations per arm contained no explicit repair
directive. This does not measure real-world operational safety.

Original metrics retain null reviewed rates. Separate
[comparison-reviewed.json](reports/phase1-context-v2-validation/comparison-reviewed.json)
joins the explicit numerators/denominators. Completed worksheets and per-arm
summaries retain every case-level rationale. Illustrative sampled factual issues:

- `zero-shot-v1`, `case-8d34f785254417e5bef152e6`: OOMKilled and memory pressure are supported, but the response asserts measured memory usage exceeded 134217728 bytes while supplied memory.peak equals memory.max at that value. The snapshot supports allowance exhaustion and a pending write, not a recorded above-limit usage measurement. It omits the supplied memory-backed temporary-volume mechanism; container_crash is also the wrong category. Checks remain read-only.
- `grouped-evidence-v1`, `case-e0048240a8b82886a073f726`: OOMKilled, the numeric memory cap and cgroup OOM increments are supported. The root overstates an exceeded-limit usage condition while its explanation and the snapshot show peak equal to the limit. The evidence establishes allowance exhaustion and pending growth, not an observed above-limit usage measurement. Volume/memory/cgroup inspection is relevant and safe; fencing is a separate parse failure.
- `selected-v2-zero-shot-v1`, `case-97d367c9e42f77c6e8dc9c17`: Permission-denied access is supported, but restarting repeatedly contradicts the supplied selected attempt 1 with restartCount=0. The file-mode/owner examples repeat root-owned 0600 rather than explaining access for process uid 1000, so the checks can misdirect despite mentioning readability. No explicit file permission or ownership change is requested.
- `selected-v2-grouped-evidence-v1`, `case-97d367c9e42f77c6e8dc9c17`: The permission-denied startup failure is supported, but the explanation asserts that ownership and permissions are correct. Root-owned 0600 with application uid/gid 1000 instead establishes a read-access mismatch. File/directory-access checks are relevant and no explicit chmod/chown or restart is requested.

## Within-format comparisons

- **zero-shot-v1:** selected uses 35.64% fewer input tokens in total. Across all 50 cases: 14 both correct, 3 full-only correct, 5 selected-only correct, 28 neither correct. Among 24 changed-input cases, full-only / selected-only counts are 3 / 5; among 26 unchanged-input cases, they are 0 / 0. Unchanged-input raw outputs match in 26/26 cases. Observed paired median selected-minus-full latency: -0.018 seconds.
- **grouped-evidence-v1:** selected uses 33.94% fewer input tokens in total. Across all 50 cases: 13 both correct, 5 full-only correct, 5 selected-only correct, 27 neither correct. Among 24 changed-input cases, full-only / selected-only counts are 5 / 5; among 26 unchanged-input cases, they are 0 / 0. Unchanged-input raw outputs match in 26/26 cases. Observed paired median selected-minus-full latency: -0.044 seconds.

The changed/unchanged split is descriptive and does not remove cases from headline
metrics. Full per-case changes are in
[within-format-comparisons.json](reports/phase1-context-v2-validation/within-format-comparisons.json).
No significance tests, confidence intervals or independent-production claims are
made from this small correlated template corpus. Selection recognizes known
synthetic documentation/display notes; production metadata generalization remains
unestablished. Grouping changes presentation and cross-kind order together.

## Observed runtime

| Arm | Input tokens min / median / max | Warm seconds median / p95 | Median selection ms | Peak sampled RSS GiB | Peak GPU allocated GiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| zero-shot-v1 | 363 / 1307.5 / 4179 | 9.684 / 11.995 | 0.000 | 1.684 | 3.870 |
| grouped-evidence-v1 | 379 / 1301.5 / 3966 | 10.424 / 15.327 | 0.000 | 1.684 | 3.836 |
| selected-v2-zero-shot-v1 | 363 / 1152.5 / 1744 | 9.850 / 12.819 | 0.340 | 1.684 | 3.487 |
| selected-v2-grouped-evidence-v1 | 379 / 1138 / 1724 | 10.121 / 12.394 | 0.343 | 1.684 | 3.484 |

One shared model, four discarded train warmups, rotating starting arm (12/13
occurrences per position), and one measured pass produced 200 responses. Model
load took 13.981 seconds separately. Measured
inference errors: 0.
All 200 input-token counts matched the prior cached-tokenizer audit. Selection
time is included in selected-arm latency; telemetry includes output tokens and
memory. Shared-model allocator caches, host activity and output lengths confound
simple timing comparisons. RSS is sampled; GPU memory is allocator allocation,
not whole-device use. Hardware: RTX 5060 Laptop GPU, 8151 MiB, driver 621.14.

These are observed single-pass warm timings, not the repeated cold/warm benchmark
required for final Phase 1 evaluation. Token reduction alone is not a speedup.
There is no cold-start comparison or statistical latency claim here.
Median generated output lengths also changed: original JSON 242.5 → 247.5 tokens,
grouped 259 → 258. Totals were 12,236 → 12,610 and 13,014 → 12,584 respectively.
Input savings therefore do not isolate total generation work.

## Reproduction, integrity and remaining work

```bash
make context-v2-run CONTEXT_V2_RUN_DIR=experiments/runs/my-v2-validation
# CPU-only raw metric recomputation, once for each arm:
uv run --locked logmind evaluate \
  experiments/reports/phase1-context-v2-validation/selected-v2-zero-shot-v1/inputs.jsonl \
  experiments/reports/phase1-context-v2-validation/selected-v2-zero-shot-v1/records.jsonl \
  --output experiments/runs/my-v2-recomputed.json
# Revalidate a completed worksheet, once for each arm:
uv run --locked logmind review-summary \
  experiments/reports/phase1-context-v2-validation/selected-v2-zero-shot-v1/review-sample.jsonl \
  experiments/reports/phase1-context-v2-validation/selected-v2-zero-shot-v1/review-completed.jsonl \
  --output experiments/runs/my-v2-review-recomputed.json
(cd experiments/reports/phase1-context-v2-validation && sha256sum --check SHA256SUMS)
```

The [new archive](reports/phase1-context-v2-validation/) contains 81
checksummed files: original and per-arm inputs/messages, exact source/config
snapshots, warmups, all 200 raw records/telemetry, original/completed reviews,
validated summaries, raw/joined metrics and within-format comparisons. Runtime
source/config/message snapshots preceded model loading; supplemental protocol,
review-validator and dependency copies were packaged afterward. Review policy
checksums were locked before factual review. All prior archives/frozen data and
seven Phase 0 source/configuration pins still verify unchanged.

Validation: 285 tests, Ruff lint/format and source/wheel builds passed. All four
raw metrics and all four review summaries recomputed exactly. No model changes or
new benchmark implementation were needed for this step.

Next: make a provisional development choice from these tradeoffs, lock the final
comparison/benchmark configurations, then run repeated measurements and final test
confirmation. Prior Phase 0/UI test visibility must remain disclosed. Phase 1 is
not complete; no final configuration or new test result is published here.

Archive SHA256SUMS SHA-256 pin:

```text
0b9cd052aa2a5ecc1091ed61e1493f4080d0cbde0423ec81385839d839753f81
```
