# Locked Phase 1 final confirmation and repeated benchmarks

Defined 2026-11-14 before any new test inference. Selection is based only on the
completed validation comparison, not a new test score. The selected original JSON
arm (`selected-v2-zero-shot-v1`) is the provisional final candidate: 19/50 valid
category matches versus 17/50 for full original JSON, validity 37/50 versus 36/50,
with sampled unsupported claims 3/13 in each arm. The improvement is small and the
review is one agent on outcome-stratified correlated examples. Grouped validation
accuracy was 18/50; grouped full macro-F1 was higher, so the candidate is chosen by
the predeclared primary accuracy metric, not dominance across all metrics.

`phase1-final-v1.json` fixes candidate/reference, source/dependency/model/data
hashes, review policy, subset IDs, repetitions and scheduling before execution.
The final command rejects source/configuration/data changes after that lock.
Development commands continue to reject test inference. Do not tune prompts,
selector, decoding, model or final choice after seeing confirmation outputs.

## Matched confirmation

Compare only full original JSON (`zero-shot-v1`) and selected original JSON on
all 50 frozen test incidents / 14 scenarios, one new paired pass. The runtime and
system instructions remain unchanged. One loaded model, longest-train warmup per
arm (discarded), alternating first arm per incident. Selection is timed and
references are validated against the actual visible context. Every output,
including invalid/missing, remains in the original full-N denominator. Original
gold is the evidence-retention denominator; per-arm reference context cannot
validate citations to dropped observations. Preserve full inputs, arm inputs,
selection decisions, raw output/errors, tokens/timing/memory and source snapshots.

Phase 0 reports/reviews and the UI already exposed this test set. This is
**confirmation on a previously visible test split**, not a newly blinded holdout.
Do not treat it as an unbiased production generalization estimate or silently
replace earlier results. Negative or mixed confirmation still closes the
measurement task; it must not trigger test-based tuning in this experiment.

## Repeated benchmark

Select one test input per category by minimum SHA-256(`42:<incident_id>`), plus
the longest serialized original PromptInput if absent. Selection uses input data
and category strata only, before predictions. This yields eight matched cases,
including a long-context stress case omitted from the earlier Phase 0 benchmark.
The lock retains exact IDs. Report the long case separately as well as the whole
subset; this is not full-corpus latency coverage or a change to quality N.

For each arm/case run three repetitions:

- Cold: a fresh Python/model process per case/arm/repetition. Alternate arm order
  across cases/repetitions. Timer runs from worker entry before application/model
  imports through first prediction, including selection, load and instrumentation.
  Interpreter startup and downloads are excluded; OS file caches are not flushed.
  Use process-lifetime peak RSS and load-inclusive PyTorch CUDA peaks, without
  resetting the load peak before the first prediction.
- Warm: one shared model, one discarded train warmup per arm, then three complete
  paired passes with alternating arm order across cases/repetitions. Use sampled
  RSS and reset per-prediction CUDA allocator peaks. Selection remains included.
  No concurrent inference workloads or heavy tests during measurements.

There are 24 cold and 24 warm measurements per arm (96 total), separate from
100 confirmation predictions and discarded train warmups. Save every raw response
and measurement, not only aggregated timings. Median and linearly interpolated
p95 use the same existing summary functions. Report tokens/output lengths,
throughput, errors/validity and peak RSS/GPU allocation/reservation. Shared-host
activity, caching and different generated lengths remain confounds. Cold and warm
RSS definitions differ; allocator memory is not whole-device usage. No statistical
speedup or independent-sample confidence claim is implied by repeated synthetic
inputs. Compare with the new matched reference, not historical cold timing.

The only runtime adapter addition is forwarding `reset_peak_memory=False` for a
cold first prediction, matching the unchanged LocalModel API. Default validation/
warm behavior stays unchanged; Phase 0 pinned prompt/generation/evaluation/
benchmark source files are not edited.

## Review, reporting and closure

Use REVIEW_PROTOCOL.md unchanged: two cases per answerable class with invalid/
abstention priority, plus one per available ambiguity group, seed-42 hash order.
Test supports 14 sampled outputs per arm, 28 total. Review raw prose against only
supplied facts even when JSON/reference validity fails. Complete and validate all
worksheets before joining factual rates. Report Codex as a single agent reviewer,
not independent human review; distinguish category/reference/syntax failures from
unsupported cluster assertions. Preserve case-level reasoning and review all
selected examples without substitutions. Sample rates are descriptive, unweighted,
outcome-stratified and correlated; not population hallucination estimates.

Keep original metrics with null reviewed rates and publish separate reviewed
joins. Compare accuracy/macro-F1, validity/abstention, retention, tokens, sampled
factual support, repeated timing/memory, and failures. Document any tradeoffs and
remaining limits rather than assuming adaptation/quantization is necessary or
successful. Freeze all results under a new checksummed archive, verify existing
archives unchanged, update the roadmap with dated HTML completion comments and
publish the final Phase 1 report. Phase 2 training is not part of this step.
