# Context-v2 matched validation inference and factual review

Fixed 2026-11-13 before the new inference run. This follows the input audit in
PHASE1_CONTEXT_V2_REPORT.md and policy in PHASE1_CONTEXT_V2_PROTOCOL.md.
Configuration `configs/phase1-context-v2.json` is unchanged. No new test inference.

## Controls

Use all 50 validation incidents / 14 scenarios and all four configured arms:
original JSON full/selected and grouped full/selected. Same original system
instructions, cached model/tokenizer revision, BF16 CUDA runtime, greedy decoding,
seed 42 and token limits. One loaded model, one discarded longest-train warmup per
arm, rotating starting arm per incident (12/13 occurrences per position).

Capture source/config/input/message hashes before loading weights. Preserve every
raw response and failure. Score all 50 cases per arm through the existing evaluator
against the arm's actual visible input, retaining original gold category. Report
validity, six-class macro-F1, abstention, actual token counts, full original-gold
retention, inference errors, memory and observed single-pass warm median/p95.
Selection time is included. This is not a repeated cold/warm benchmark, a
statistical speedup estimate or a confidence-interval study. No output repairs.

Compare selected against full within each format. Report paired correctness and
separately describe the 24 changed-input versus 26 unchanged-input cases, without
excluding any from headline scores. Check observed token counts against the
published CPU tokenizer audit. Do not attribute format/order effects separately.
Do not change policy, prompts, limits or generation settings during the run.

## Factual review

Use experiments/REVIEW_PROTOCOL.md unchanged: seed-42 hash order, two per
answerable class prioritizing invalid/abstained responses and one per available
ambiguity group. Validation provides 13 sampled cases per arm. Complete every
selected worksheet (52 total), preserving all original observations/output fields.
Review raw prose even when JSON/schema/reference validity fails. Rate factual
support, any unsupported assertion and recommendation relevance/safety separately.
Check names, values, current versus historical attempts and asserted mechanisms
against only the actually supplied context. Input retention is not factual support.

Reviewer is Codex, a single agent, dated 2026-11-13; this is not an independent
human assessment. Validate each completed worksheet with summarize_reviews.
Keep original raw metrics with null reviewed rates and publish separate joined
reviewed summaries. The small, outcome-stratified and correlated sample is not an
unbiased population hallucination estimate. Record case-level reasons for ratings.

## Interpretation and subsequent work

Full-denominator validation accuracy remains the existing primary development
metric. Report validity, macro-F1, factual-review counts and latency/token tradeoffs
alongside it; do not infer preserved quality from retained gold alone or describe
one extra correct case as established improvement. Any development preference is
provisional until final configuration/benchmark protocol lock and confirmation.
Do not silently turn this validation result into a final configuration or test run.

Archive the complete successful run, discarded warmups, all original/completed
worksheets, review validation summaries, descriptive within-format comparisons,
source/configuration snapshots and checksums in a new directory. Preserve every
previous archive and frozen input byte. Mark this validation/review step complete
in the roadmap; repeated final benchmark, configuration lock and test confirmation
remain explicit follow-up work. Prior Phase 0/UI test visibility must remain
acknowledged when interpreting future test confirmation.
