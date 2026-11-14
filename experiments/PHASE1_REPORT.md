# Phase 1 final report: prompts and context reduction

Completed 2026-11-14 under the [locked final protocol](PHASE1_FINAL_PROTOCOL.md).
The validation-selected original-JSON context-v2 candidate produced **23/50
correct diagnoses (46%)**, versus **25/50 (50%)**
for the newly measured full original-JSON reference: 2 fewer correct cases.
Candidate test inputs used **34.75% fewer input tokens**, retaining all
**174/174 original gold excerpts**. These measurements complete Phase 1; they do
not establish production generalization or permission to execute recommendations.

The validation gain did not carry over to confirmation. The repeated benchmark
shows similar median latency and worse candidate p95, alongside lower peak GPU
allocation. Filtering is a demonstrated input reduction, not an established overall
diagnostic or speed improvement. The locked candidate was not changed after test.

**Prior test visibility:** Phase 0 reports/reviews and the UI had already exposed
this frozen split. This is confirmation on a previously visible test set, not a
newly blinded holdout. Candidate/reference, exact source/dependency/model/data
hashes, benchmark IDs, repetitions and review protocol were fixed in
[phase1-final-v1.json](configs/phase1-final-v1.json) before new test inference.
No policy, prompt, decoding, model or final-candidate tuning followed confirmation.

## Experiments and candidate selection

Phase 1 first compared the original full JSON observation array against grouping
all evidence by kind, with identical system instructions and pinned Qwen3-1.7B
revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`. Validation accuracy was
34% original / 36% grouped, with validity 72% / 66%.

Context-v1 conservatively retained anchors/signals/structured diagnostics/stream
boundaries/neighbors but compressed none of the frozen train/validation inputs.
Context-v2 adds a narrow whole-note allowlist for synthetic documentation/display
metadata; unknown metadata and all diagnostic content stay protected. Validation
retained 166/166 original gold excerpts, saving 35.64% / 33.94% total input tokens
in original/grouped format. The matched four-arm validation run found 34% → 38%
accuracy for original JSON and 36% → 36% for grouped. Sampled unsupported claims
remained 3/13 and 5/13 respectively. The original-JSON candidate was selected by
the preregistered primary accuracy metric, despite full grouped input's higher
validation six-class macro-F1. This was not dominance across all metrics.
See [format results](PHASE1_FORMAT_REPORT.md), [v1 findings](PHASE1_CONTEXT_REPORT.md),
[v2 input audit](PHASE1_CONTEXT_V2_REPORT.md) and
[matched validation/review](PHASE1_CONTEXT_V2_VALIDATION_REPORT.md).

## Final test confirmation

| Arm | Accuracy | Six-class macro-F1 | Valid outputs | Valid abstentions | Sampled unsupported factual claims |
| --- | ---: | ---: | ---: | ---: | ---: |
| zero-shot-v1 | 25/50 (50%) | 0.4821 | 45/50 | 0/50 | 8/14 |
| selected-v2-zero-shot-v1 | 23/50 (46%) | 0.4442 | 43/50 | 0/50 | 8/14 |

Both arms ran on all 50 test incidents / 14 scenarios, with original gold category
labels, unchanged system instructions, model revision, BF16 CUDA/SDPA runtime,
greedy generation, seed 42 and token limits. One model, one discarded train warmup
per arm and alternating arm order per incident produced 100 fresh predictions.
Every parse/schema/reference failure remains incorrect in the full denominator.
No response repair, example substitution, inference retry or data regeneration
was used to improve scores. Per-arm parsing/evaluation uses actual visible
observations; citations to dropped notes are invalid. Original gold is always the
retention denominator, separate from reduced per-arm evidence lists.
Neither arm produced a valid abstention on the two insufficient-evidence cases.

Original observations: 673; candidate retained observations: 254. Full confirmation
input totals: 90,895 reference versus 59,306 candidate.
Paired correctness: 22 both correct, 3
reference-only correct, 1 candidate-only correct,
24 neither correct. Filtering changed 24/50
inputs. Full per-case outcomes, confusion matrices, per-class and ambiguity supports,
validity, automatic flags and raw prose are in the [final archive](reports/phase1-final-v1/).
No inferential confidence claims are made from correlated synthetic variants.

## Factual review

The unchanged seed-42 outcome-stratified policy selected 14 outputs per arm / 28
total, including invalid responses and both ambiguity groups. Codex reviewed every
selected raw response against its actually supplied context on 2026-11-14. All
completed worksheets passed the existing validator without modifying original
observations/output. This is a single agent assessment, not independent human
review. Rates are descriptive for these small unweighted samples, which prioritize
invalid/abstained outputs and can differ in case membership; they are not unbiased
population hallucination estimates. Syntax, reference and taxonomy errors were
distinguished from unsupported cluster assertions, with case-level reasoning
retained. Ambiguous verification wording was not treated as an explicit repair
unless a mutation was directed.

Original metrics keep reviewed rates null. The separate
[confirmation-reviewed.json](reports/phase1-final-v1/confirmation-reviewed.json)
joins explicit review numerators/denominators and relevance/safety counts. The
complete original and completed worksheets are in each confirmation arm directory.
Retention and automatic flags are screening evidence, not substitutes for review.

All 50 reference raw responses reproduce Phase 0 exactly. The fresh reference
review flags 8/14 versus the archived 9/14; one judgment differs on
`case-e3797356aa5caaf36eeac821`. The earlier review treated generic excessive-memory
wording as an unsupported container-usage mechanism, while this review accepted
it as a broad OOM restatement without an asserted measured limit breach or leak.
All 14 underlying review facts match; the other factual flags agree. This is
reviewer interpretation variability on identical outputs, not a model improvement.
[review-history.json](reports/phase1-final-v1/review-history.json) preserves both
rationales, and the original Phase 0 review remains unchanged.

## Repeated latency and memory

Eight fixed matched test inputs: one seed-42 hash-min case per category plus the
longest serialized original input, selected before predictions. Three repetitions
per case/arm/mode produced 24 cold and 24 warm observations per arm (96 total),
separate from the 100-case confirmation and discarded train warmups.

| Arm / mode | N | Median seconds | p95 seconds | Peak RSS GiB | GPU allocated / reserved GiB | Valid outputs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| zero-shot-v1 / cold | 24 | 16.719 | 20.207 | 4.028 | 3.829 / 3.961 | 24/24 |
| zero-shot-v1 / warm | 24 | 10.784 | 11.891 | 1.698 | 3.828 / 4.064 | 24/24 |
| selected-v2-zero-shot-v1 / cold | 24 | 16.886 | 23.862 | 4.028 | 3.485 / 3.543 | 24/24 |
| selected-v2-zero-shot-v1 / warm | 24 | 10.753 | 16.041 | 1.698 | 3.483 / 4.064 | 24/24 |

Cold starts a fresh Python/model process for each case/arm/repetition, with paired
order alternating across cases/repetitions. Worker entry through first prediction
includes application/runtime imports, model load, selection, generation, parsing
and instrumentation; interpreter startup/downloads are excluded and OS file caches
are not flushed. Cold RSS is process-lifetime peak; CUDA load peaks are preserved
by forwarding the existing reset flag without changing generation code.

Warm uses one shared loaded model, one discarded train warmup per arm and three
complete paired passes with alternating order. Selection is included. RSS is
sampled and per-prediction CUDA allocator peaks reset. p95 uses linear interpolation.
Shared-host activity, allocator/OS caches and varying output lengths remain
confounds; allocator memory is not whole-device usage. Repeated inputs are not
independent production incidents and timing statistics do not imply a statistical
speedup. Full raw measurements and throughputs are retained.

Hardware/runtime: RTX 5060 Laptop GPU (8151 MiB), driver 621.14, BF16 CUDA/SDPA
and four Torch CPU threads. The measured manifests and
[hardware.json](reports/phase1-final-v1/hardware.json) retain exact software and
host details. This was one shared-host machine, not a hardware comparison.

The long-context stress case is reported separately (three repeats per arm/mode):

| Arm / mode | N | Median input tokens | Median output tokens | Median seconds | p95 seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| zero-shot-v1 / cold | 3 | 3903 | 263 | 17.217 | 17.426 |
| zero-shot-v1 / warm | 3 | 3903 | 263 | 11.400 | 11.728 |
| selected-v2-zero-shot-v1 / cold | 3 | 1457 | 269 | 17.310 | 17.590 |
| selected-v2-zero-shot-v1 / warm | 3 | 1457 | 269 | 10.800 | 10.907 |

[benchmark-strata.json](reports/phase1-final-v1/benchmark-strata.json) also separates
the seven-category subset and every individual case. Benchmark validity does not
replace full-test quality; the eight-case subset does not cover full-corpus latency.
Compare these newly paired timings, not historical Phase 0 cold/warm measurements.

## Reproduction and integrity

The locked implementation, 291 passing tests, Ruff checks and source/wheel builds
preceded execution. Tests cover full-denominator confirmation, visible-context
checksums, changed-input/source rejection before model loading, repeated subset
coverage/order and cold load-peak forwarding. Every final metric, review summary
and benchmark aggregate was recomputed from raw artifacts. All prior archives,
seven Phase 0 pinned source/configuration files and frozen v1 remain unchanged.

The archive contains 237 checksummed files including all raw confirmation and
benchmark responses, original/selected inputs, selection decisions/retention,
source/config/dependency locks, warmups, original/completed reviews, aggregate and
per-case measurements, and a captured reproduction bundle without model weights.
Copy reproduction/ to a writable directory before installation or execution;
do not generate environments or bytecode inside the sealed archive. The captured
bundle's CPU-only source/data lock and metric/review reproduction checks are in
reproduction-check.json. GPU execution requires the pinned optional runtime and
cached public model/tokenizer revisions, as in Phase 0.

```bash
make phase1-final-run PHASE1_FINAL_RUN_DIR=experiments/runs/my-phase1-final
# Verify the sealed final archive:
(cd experiments/reports/phase1-final-v1 && sha256sum --check SHA256SUMS)
```

## Conclusion and next phase

Phase 1 is complete as a measured, reproducible experiment. Token reduction,
diagnosis/validity, sampled factual support and repeated latency/memory are reported
with their tradeoffs. The final candidate remains the validation-locked original
JSON/context-v2 configuration; confirmation was not used to retune it. The narrow
synthetic-note allowlist and previously visible test data limit generalization.
The next planned phase is adaptation, with a train-only memory feasibility pilot and a LoRA/QLoRA choice under an
independently fixed train/validation protocol. Inference allocation alone does not
establish training fit. No training,
quantization, production deployment or cluster repair was performed here.

Archive SHA256SUMS SHA-256 pin:

```text
20ef92e8b7f8f9dbfd0e98dc4313b19bb4ad7c71aab48affbef9e4de5c16d732
```
