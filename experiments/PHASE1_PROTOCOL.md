# Phase 1, step 1: full-information presentation comparison

Fixed before new development inference on 2026-11-13. Experiment configuration:
`configs/phase1-format-v1.json`. The runner captures its exact configuration,
source hashes/copies, dataset pin, input bytes, and messages before loading weights.

## Question and arms

Does grouping supplied evidence improve the fixed model's diagnosis, compared
with the original full-snapshot zero-shot prompt?

| Arm | Supplied representation |
| --- | --- |
| `zero-shot-v1` | Exact Phase 0 `prompts.messages(PromptInput)`: original full JSON observation array. This is the unselected/raw reference; Phase 0 already used JSON, not a concatenated raw-log string. |
| `grouped-evidence-v1` | Same incident ID and every observation, grouped as metadata, status, termination, event, and log. Each group's key supplies the kind; original IDs, text, details, and within-kind order are preserved. |

Both arms use the **identical original system instructions**. No examples,
root-cause hints, output repairs, rewritten facts, filtering, or truncation are
introduced. Grouping changes representation and cross-kind order together; this
experiment does not separately attribute those effects. Context selection is the
next step, after this full-information reference is measured.

The formatter accepts only `PromptInput`. Labels, scenario/split identifiers,
gold excerpts, and expected checks are excluded. A CPU audit reconstructs the
input from each representation, compares every supplied fact by observation ID,
and separately measures retained gold excerpts offline. All must be retained.

## Data and controls

- Frozen v1 external manifest pin:
  `c60c7ebcdbcee390c571627dc1e2b444eb380e6197f64304eb42bc3d17b04d87`.
- Train supports development and discarded warmups. Full validation (50 records,
  14 scenarios) supports this paired comparison. Only train can use the optional
  seven-case stratified smoke. The runner rejects test and validation subsampling.
- Model/tokenizer: the existing Qwen3-1.7B revision
  `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`, BF16 CUDA/SDPA, four threads,
  greedy generation, thinking disabled, seed 42, 16,384 input / 512 new-token caps.
  Original model-config bytes must match SHA-256
  `63f3140f1dfdff742c21abd2baa2b304d3dc9259140953372284a9c63dd50040`.
- The unchanged Phase 0 runtime loads one shared model. A tokenizer-message
  adapter local to that model instance substitutes only the message representation;
  tokenization, generation, parsing, validation, and telemetry remain the original
  path. Calls are sequential and restore the original tokenizer even on failure.
- Failure-handling amendment before the restarted comparison: an initial attempt
  stopped after 42 saved predictions when a wrong-incident response reached an
  overly strict envelope validator. The envelope now preserves that parsed response
  only when reference errors are recorded. The unchanged evaluator still scores
  it invalid against the full denominator. No prompts, generation settings, or
  category scoring changed. Preserve the partial attempt separately and restart
  both arms from the beginning; do not splice predictions between attempts.
- Discard one warmup per arm using the longest serialized train input. Save its
  own input checksum/record separately. Alternate arm order per measured incident
  (25 first positions each on full validation) to reduce first-position effects.

## Outcomes and interpretation

Report full-N category accuracy, six-class macro-F1, supports/confusion matrices,
JSON/schema/reference validity, and abstention using the existing evaluator.
Invalid/missing outputs remain in N. Save raw envelopes, valid-only exports,
actual input/output tokens, latency, memory, source/config pins, and per-arm review
worksheets. Evidence retention is an input audit, not proof of factual support.

Full-denominator validation accuracy is the primary development selection metric.
This first comparison does not select the final Phase 1 configuration: context
selection, factual review, and a final configuration lock remain pending. Report
validity/macro-F1 alongside accuracy rather than hiding tradeoffs. Reviewed
hallucination rates stay null until a complete worksheet is rated and checked
using the existing review validator; automatic flags are not substitutes.

Latency is a **single paired warm pass**, including message assembly, generation,
parsing, and instrumentation. The adapter also receives the legacy message call
before substituting the measured presentation. Do not equate these timings with
the repeated Phase 0 cold/warm benchmark or claim statistical speedups. Variants
are correlated within scenarios; report scenario support, not 50 independent causes.

Phase 0 held-out results/reviews and the evaluation UI have already exposed test
cases. This is not a newly blinded test set. No new test predictions or selection
on test performance are allowed in this development command. Final confirmation
uses the existing test split only after the Phase 1 configurations are fixed,
with prior visibility disclosed. Existing frozen data, published archives, legacy
prompts/runtime, and the pinned Phase 0 UI remain unchanged.

## Commands and artifacts

```bash
make phase1-audit
make phase1-run
# Optional integration-only train smoke:
uv run --locked --extra model logmind phase1-run --split train --smoke \
  --output experiments/runs/phase1-format-v1-train-smoke
```

Choose new `PHASE1_AUDIT_DIR` / `PHASE1_RUN_DIR` paths for another execution.
The audit is CPU-only; inference uses the optional cached model runtime. No weights
are downloaded by the experiment itself. The UI still runs the fixed Phase 0
configuration; these development comparisons are separate CLI research artifacts.

`plan.json` and `source/` precede inference. `inputs.jsonl` preserves original
labeled records for evaluation, while each arm's `messages.jsonl` contains only
model-visible data. `records.jsonl`, `telemetry.jsonl`, `metrics.json`,
`review-sample.jsonl`, `run.json`, and `predictions-valid-only.jsonl` are stored per
arm. `comparison.json` joins their measured results without replacing Phase 0.
`progress.json` marks running/completed/failed/interrupted work; atomic per-arm
checkpoints retain completed records if interrupted. Existing outputs are refused.
