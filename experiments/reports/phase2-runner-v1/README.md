# Phase 2 runner readiness v1

Verification on 2026-11-14, before full training. This archive records the
execution-source lock, CPU preparation/reproduction checks and test/build results.
No trained experiment adapter or train/validation/test predictions are included.
The model tests use a tiny random CPU Qwen3/PEFT model; orchestration uses an
explicit fake backend. These checks do not measure diagnosis quality or establish
that the complete CUDA experiment has succeeded.

The lock binds the committed repository's executable sources, training tests,
scientific plan, dependencies and installed package versions. This small archive
is verification evidence, not a standalone application or model-weight bundle.
From a matching checkout with locked model/training extras installed, run
`make training-execution-verify`. A preparation snapshot was copied to a writable
temporary checkout and all 14 training-specific tests passed there; all 50
approved target texts/token IDs were regenerated exactly without dataset inference.
Full training will create its own captured reproduction snapshot and raw results.

SHA256SUMS covers these evidence files; external pins are in PHASE2_RUNNER_REPORT.md.
