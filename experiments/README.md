# Baseline experiments

Phase 2 selected BF16 LoRA through a [train-only memory pilot](PHASE2_MEMORY_REPORT.md)
under the [fixed protocol](PHASE2_MEMORY_PROTOCOL.md): 4.850/5.113 GiB peak
allocated/reserved VRAM on the longest complete training sequence.
`make training-memory-pilot` measures three disposable BF16 LoRA optimizer steps
on the longest complete training sequence; no validation/test inference or adapter
checkpoint is produced. Use `TRAINING_PILOT_DIR` to choose a fresh output directory.
The [raw archive](reports/phase2-lora-memory-v1/) includes a CPU-verified captured
reproduction bundle. The [complete train-target audit](PHASE2_TARGET_REPORT.md) now resolves the
output budget: maximum 484 tokens including EOS, all 50 targets reviewed.
The [fixed training protocol](PHASE2_TRAINING_PROTOCOL.md) and
[scientific plan](configs/phase2-lora-v1.json) now lock epochs, validation selection
and final evaluation. `make training-plan-verify` checks the preparation/data/review
pins. The [training runner](PHASE2_RUNNER_REPORT.md) is implemented and tested, with
a separate [execution lock](configs/phase2-lora-execution-v1.json).
`make training-execution-verify` checks its code/runtime pins without loading
weights; `make training-run` launches the fixed 39-update / 200-validation-prediction
experiment in a new directory. The [completed training/validation report](PHASE2_TRAINING_REPORT.md)
records 39 updates and 200 validation predictions: epoch 2 was selected at 41/50
correct (82%) versus 17/50 (34%) base, with 47/50 valid outputs. The
[raw results archive](reports/phase2-lora-v1-validation/) preserves all epochs and
captured reproduction inputs. All three adapter tensors are retained locally at
published paths/hashes, not bundled in Git. No final test inference or prediction
factual review has run; final selected-adapter/source locking is the next step.

Phase 1 is complete: see [PHASE1_REPORT.md](PHASE1_REPORT.md), the
[locked final protocol](PHASE1_FINAL_PROTOCOL.md), and
[confirmation/benchmark/review archive](reports/phase1-final-v1/). The candidate
saved 34.75% test input tokens but scored 46% accuracy versus 50% reference,
with similar median latency and worse p95. No overall improvement is established.
The final archive includes a CPU-verified captured reproduction bundle. Prior
test visibility, single-agent review and all earlier results remain disclosed.

The versioned [context-v2 input audit](PHASE1_CONTEXT_V2_REPORT.md) removes only
allowlisted documentation/display notes and retains all original gold excerpts.
Validation token reduction is 35.6% for original JSON and 33.9% for grouped input.
Use `make context-v2-audit`, then `make context-v2-tokens`; both operate on inputs
only. The [protocol](PHASE1_CONTEXT_V2_PROTOCOL.md) defines the frozen policy.
The separate [matched validation comparison](PHASE1_CONTEXT_V2_VALIDATION_REPORT.md)
is now complete: 200 predictions and 52 validated single-agent reviews.
Selected original JSON scored 38% versus 34% full; grouped remained 36%.
Sampled unsupported-claim counts were unchanged within format and timing showed
no consistent benefit. `make context-v2-run` reproduces the experiment in a new
directory. Final locking, benchmarks and confirmation are recorded in the final report.

The context selector is implemented and audited; see
[PHASE1_CONTEXT_REPORT.md](PHASE1_CONTEXT_REPORT.md) and its
[fixed protocol](PHASE1_CONTEXT_PROTOCOL.md). `make context-audit` is CPU-only;
`make context-smoke` checks an explicitly augmented train fixture on GPU.
The four-arm `make context-run` command is available, but this policy retains
all current train/validation observations, yielding identical within-format inputs.
No new corpus-quality or latency benchmark claim follows from the integration probe.

Phase 1 began with the fixed full-information presentation comparison in
[PHASE1_PROTOCOL.md](PHASE1_PROTOCOL.md). `make phase1-audit` checks both views on
CPU; `make phase1-run` measures the matched full-validation comparison. Existing
system instructions and all observations are retained. Context filtering was
measured separately; this development run does not replace the Phase 0 archive.
The completed [format comparison](PHASE1_FORMAT_REPORT.md) and its
[raw archive](reports/phase1-format-v1/) retain both full-validation arms and the
initial failed attempt separately. Grouping added one correct case while reducing
validity; no final configuration has been selected.

The deterministic rules baseline uses CPU only and requires no cluster or model. It consumes `PromptInput` (incident ID and observations), not labels, scenario IDs, gold evidence, or expected actions. It uses explicit termination/events and matched application-error/exit evidence, honors supplied container/attempt selection, and abstains for missing, conflicting, or multi-container evidence. It does not execute recommended checks.

Development used frozen v1 train/validation. Phase 0 is now complete: source/configuration hashes were fixed before both baselines ran on the same held-out test set. See [the report](PHASE0_REPORT.md), [reproduction commands](PHASE0_REPRODUCE.md), and [raw evidence](reports/phase0/). Do not tune against held-out outputs or overwrite this baseline archive.

```bash
make rules
make evaluate
# New runs need a fresh directory; existing runs are never overwritten:
make rules RULE_SPLIT=train RUN_DIR=experiments/runs/rules-v1-train
# Equivalent CLI:
uv run --locked logmind predict-rules --dataset data/frozen/v1 --split validation --output experiments/runs/another-validation-run
```

`make rules` defaults to `RULE_SPLIT=validation` and `RUN_DIR=experiments/runs/rules-v1-validation`. The run verifies the frozen release before prediction and writes:

| File | Meaning |
| --- | --- |
| records.jsonl | Authoritative PredictionRecord envelopes, including raw responses, errors, timing, and run metadata. |
| predictions.jsonl | Parsed prediction convenience export; **never use this valid-only file as the evaluation denominator**. |
| run.json | Dataset checksum/version/split, exact rules source hash, environment, and no-model/no-prompt settings. |
| rules.py, evaluation.py, pipeline.py, schemas.py | Captured source for reviewing the run and metric behavior. |
| metrics.json | Full-denominator classification, validity, abstention, and automatic-flag counts. |
| review-sample.jsonl | Unfilled review worksheet selected by the policy in REVIEW_PROTOCOL.md. |

Each record's elapsed_seconds includes prompt-input construction, rules, serialization, and parsing; it is not the repeated cold/warm benchmark required later. Run IDs identify the rules revision and input checksum; separate executions can have the same configuration ID but different timings. Run outputs are ignored by Git; retain/copy relevant reports deliberately when publishing results.

The evaluate CLI re-parses raw_response instead of trusting a stored parsed prediction. Unknown/duplicate IDs, mixed runs, or mismatched dataset checksums are errors. Missing incident outputs stay in N and count as incorrect, including when records.jsonl is empty. Malformed model text belongs inside a structurally valid PredictionRecord; malformed envelope JSONL is an artifact error and aborts evaluation. No invalid response is repaired or substituted.

Headline accuracy requires a schema/reference-valid exact category match. Macro-F1 averages the six answerable classes, with undefined per-class precision/recall/F1 set to zero. An insufficient_evidence prediction on an answerable case is a false negative; a class prediction on an insufficient-evidence case is a false positive. Invalid/missing outputs enter the invalid confusion-matrix column and are false negatives for their answerable gold class. Zero-support classes still enter the six-class mean as zero; report supports with the metric.

Validity rates use all N incidents as denominator: JSON parse, strict schema, and complete reference validity are separate. The full valid-output rate requires all three; unknown evidence IDs and wrong incident IDs invalidate classification even if the category matches. Answerable accuracy and correct abstention rates are reported separately, including missing_diagnostics versus target_ambiguity support.

Automatic flags cover nonexistent evidence IDs, explicitly quoted resource names absent from the input, and explicit exitCode/restartCount claims inconsistent with supplied selected-attempt numeric fields. This deliberately narrow detector can miss unsupported prose, unquoted names, and temporal contradictions. Flags may need contextual review; zero flags is not a measured zero hallucination rate. `reviewed_hallucination_rate` remains null until a completed review provides numerator/denominator. See [review protocol](REVIEW_PROTOCOL.md).

The raw run metrics retain null reviewed rates; separate published *-test-metrics-reviewed.json files join completed, validated single-agent reviews. Rules had 0/14 and the model 9/14 sampled predictions with unsupported factual claims. Classification and benchmark artifacts remain unchanged by review. Optional GPU commands are make model-setup, download-model, model, and phase0-benchmark; see the reproduction guide for fresh run paths and all settings.
