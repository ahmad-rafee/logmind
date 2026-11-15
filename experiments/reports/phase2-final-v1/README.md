# Phase 2 final confirmation, review and benchmarks

Completed 2026-11-15 under the pre-test final lock/protocol. Epoch 2 was fixed by
validation before new test inference. All 100 quality predictions, 48 cold and 48
warm measurements completed with zero inference errors, plus four discarded train
warmups. Original metrics keep reviewed rates null; confirmation-reviewed.json
joins only completed validated review summaries. There was no test-based retuning.

Reference judgments are explicitly carried forward after all 50 raw responses and
all 14 immutable worksheet facts matched the Phase 1 final reference. The adapter
has a fresh single-agent review. Neither is independent human review or an unbiased
population hallucination estimate. Review history/provenance and exact notes are
retained. Warm arms ran in separate base-then-adapter blocks per the pre-test
execution amendment; cold sample order alternated. Timings do not prove a causal
speedup. Prior test visibility and correlated synthetic variants remain explicit.

The selected adapter tensor is omitted from Git. See adapter-tensor-retention.json
for exact retained local paths, size and SHA256. The adapter/SHA256SUMS index lists
that omitted file; restore it before checkpoint verification. The top-level index
covers only files actually bundled. Cached base weights are also omitted.

For CPU reproduction, copy this archive to a writable run directory and use the
captured reproduction/ checkout as the imported package/project. Restore the exact
tensor at copied adapter/adapter_model.safetensors. Also reconstruct the historical
reproduction/experiments/runs/phase2-lora-v1/ path: copy selection.json,
execution-lock.json, targets.jsonl and checkpoints/epoch-2/ metadata from the
captured training results archive, restoring the same epoch-2 tensor there.
Then phase2_final.verify_prepared(copied_project, copied_run) verifies pins.
Recompute quality via pipeline.evaluate_files, reviews via review.summarize_reviews
and benchmark aggregates via benchmark.summarize. The captured CPU check passed
all of these without model inference/training. Never execute/install inside this
published archive. Re-running GPU measurements requires a fresh output directory.

SHA256SUMS covers raw outputs, review notes, derived strata, original inputs,
source/dependency/protocol snapshots and reproduction evidence. Its external pin
is published in experiments/PHASE2_FINAL_REPORT.md. Presentation artifacts are
separately generated from presentation/evidence.json and indexed in that folder.
