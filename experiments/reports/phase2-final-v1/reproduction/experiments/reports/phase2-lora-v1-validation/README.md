# Phase 2 LoRA v1 training and validation

Completed 2026-11-14: 39 optimizer updates, 150 train visits, 200 validation
predictions and four discarded train warmups. Epoch 2 was selected by the fixed
validation rule; no test inference occurred. See selection.json, summary.json,
raw train/validation progress/outputs, configurations and captured reproduction/.
All invalid outputs remain in the full 50-case denominator; review worksheets
remain unfilled and reviewed factual-support rates remain null.

Adapter safetensors are retained locally in the original experiments/runs/
phase2-lora-v1/checkpoints/epoch-{1,2,3}/ paths, not bundled in Git. Exact paths,
byte counts, tensor hashes and full checkpoint inventory pins are recorded in
checkpoint-tensor-retention.json. Each checkpoint SHA256SUMS intentionally lists
its omitted tensor file; restore that exact file before checkpoint verification
or inference. The top-level archive inventory covers only files actually bundled.
No base model weights are bundled either. Local retention is not remote storage.

Copy this archive to a writable directory before using its reproduction inputs.
To recompute metrics/selection, restore or symlink all three exact tensor files,
set the copied request.json project to the copied reproduction/ checkout, import
that checkout's src/, and call training_runner.finalize_validation on the copied
run directory. The captured CPU check did this and reproduced all metrics and
selection without model inference or training. Do not execute/install inside the
published archive. To reproduce training from scratch, use the captured checkout,
cached pinned base weights and a new output directory; resume is unsupported.

SHA256SUMS pins all bundled raw/derived/source artifacts. Its external SHA256 is
in experiments/PHASE2_TRAINING_REPORT.md. Final test confirmation requires a new
selected-adapter/final-execution lock and is not part of this completed run.
