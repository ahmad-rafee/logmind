# Train supervision audit: gold-excerpts-v2

All 50 train cases / 14 scenarios, reviewed by one Codex agent on 2026-11-14.
No model inference, validation/test target construction or gradient updates.
`targets.jsonl` contains exact target text, token IDs/counts and prompt/target hashes.
`review-sample.jsonl` is the original unfilled worksheet; `reviews-completed.jsonl`
is its complete approved review, validated in `review-summary.json`. The mechanical
`audit.json` keeps its original pending-review marker; use the separate summary
for approval. `variant-invariants.json` records per-row baseline correspondence.
`reproduction/` is the target-builder/input/dependency source snapshot, not a full
standalone application bundle. Recreate with `make training-target-audit` from a
matching repository checkout and cached pinned tokenizer, using a fresh output.
No weights or adapters are included. SHA256SUMS covers every archive file; its
external pin is published in PHASE2_TARGET_REPORT.md and the later training plan.
