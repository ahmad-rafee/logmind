# Phase 2 final execution v1

Fixed before new test inference, 2026-11-14. The original scientific protocol and
training results remain immutable. This final lock binds epoch 2's full checkpoint
inventory, all three published validation metrics and deterministic selection,
frozen data, unchanged model/prompt/512-token decoding, installed runtime and every
current execution source. Historical training sources are verified against their
published captured snapshot; later CLI additions do not rewrite that experiment.

Quality: one fresh base process then one fresh selected-adapter process, all 50
test cases each. Both use identical full original JSON observations, no repair,
no truncation, no re-training or test-based selection. BF16 base, FP32 unmerged
adapter, eval/no gradients, greedy cache-enabled generation. One separately saved
discarded fixed train warmup per arm. Invalid/missing predictions stay incorrect
in N=50. Keep original raw outputs and errors, source/config/adapter identities,
token counts, telemetry and unchanged preregistered review samples. Single-agent
review is disclosed; all sample records must be reviewed before joining a rate.

Benchmark IDs and warmup train ID are exactly those already fixed by Phase 1 and
copied into the Phase 2 scientific plan. Cold: eight cases × three repetitions ×
two arms = 48 fresh processes; alternate arm order per case/repetition. Timing
begins at worker entry before imports, checks, model/tokenizer/adapter load and
prediction; interpreter startup/downloads excluded, OS caches not flushed. Cold
CUDA peaks retain loading; RSS uses process-lifetime maximum.

**Pre-test warm-order amendment:** isolated arms are loaded in separate processes,
base first then adapter, with one fixed train warmup per arm and three repetitions
over all eight cases (48 measured predictions total). The single 8 GB GPU cannot
comfortably retain two independent models alongside desktop use. Thus the original
protocol's alternating per-pair order is met for cold but **not warm** measurements.
Warm blocked order is a potential time/temperature/cache/host confound and must
remain explicit in the report and presentation; no guaranteed causal speedup is
claimed. This clarification is fixed before seeing any new test outcomes, not
chosen to improve results. Warm timers exclude loading/warmup, reset CUDA peaks
per prediction, and sample process RSS. Neither optimizer nor training graph is
retained. No CPU parking, shared-base aliasing, model merging or quantization.

The final dataset has prior visibility from Phase 0/1 reports/reviews/UI; it is
confirmation, not a new blinded holdout. Report all classes, ambiguity supports,
full-denominator accuracy/validity/F1, per-scenario and paired correctness, plus
the complete factual review. No confidence or deployment/generalization claim
from correlated synthetic variants. Benchmark subset validity is not full-test
validity. Show median/p95 and longest-input strata separately with token/memory
scopes. Preserve failures, never overwrite/retry for better output or change the
selected adapter after test. Use new output directories only.

After measurements, archive raw outputs, checkpoint manifests/retained tensor
locations, complete captured source/dependency/data inputs and external SHA256SUMS.
CPU-recompute metrics/reviews/benchmark aggregates. Keep earlier archives fixed.
Only then close Phase 2 and prepare the presentation with actual results and
explicit limitations. Phase 3 quantization remains future work, not completed.
