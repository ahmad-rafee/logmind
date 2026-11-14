# Phase 2 BF16 LoRA memory pilot v1

Train-only disposable feasibility run, 2026-11-14; no adapter checkpoint.
See `result.json`, `token-audit.json`, `longest-train-example.json` and the captured
`reproduction/experiments/PHASE2_MEMORY_PROTOCOL.md` for the fixed procedure.
The decision applies to the measured sequence/settings, not all possible inputs.

`result.json` pins every runtime source, dependency file, protocol, model config
and training input captured before model loading. `SHA256SUMS` additionally covers
all archive files, including supplementary frozen release/reproduction inputs,
post-run hardware information and the CPU reproduction check. Cached model weights
are intentionally omitted. The external inventory pin is in PHASE2_MEMORY_REPORT.md.

To rerun, copy the entire `reproduction/` directory to a writable location first,
then run `make training-setup`, cache the pinned model with `make download-model`
if needed, and `make training-memory-pilot`. Use a new output directory for every
run. Never install or execute inside this sealed archive. The captured CPU check
recreates all training targets/token lengths and selection; it does not rerun GPU
training, prove bitwise numerical determinism or measure quality.
