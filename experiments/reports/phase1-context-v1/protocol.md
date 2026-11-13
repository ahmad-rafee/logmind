# Phase 1, step 2: deterministic context selection

Implementation: `context_selection.py`, version `context-v1`, two neighbors.
Development command configuration: `configs/phase1-context-v1.json`.
The policy below is fixed before the GPU integration probe. No test inference.

## Selection policy

Accept `PromptInput` only. Retain whole observations, original IDs/text/details
and input order. Never infer a category or target, rewrite text, trim individual
logs, deduplicate observations, or enforce a token budget.

- Keep all metadata, status and termination observations, including completed
  attempts, historical signals, contradictory targets and missing diagnostics.
- Keep structured warning/error levels and generic failure/error/exception,
  unavailable-resource and missing-diagnostic signals in text/reason/message.
- Keep logs with structured diagnostic fields beyond stream identity, timestamps,
  level/severity and message/reason fields. Numeric memory samples can matter
  without containing error keywords.
- For each event or log signal, retain up to two preceding/following records from
  the same kind/namespace/pod/container/attempt/source stream. This means supplied
  stream order, without assuming chronology. Neighbor expansion is not recursive.
  Missing identities stay separate from explicit identities; no target filtering.
- Keep each event/log stream's first and last records as boundary context when
  diagnostic anchors/signals exist. This preserves sparse stdout context even
  when the error is on stderr. Boundaries alone do not trigger neighbor expansion.
- If no anchors or signals exist, retain the complete input as an explicit fallback.

Save a decision and reasons for every observation, the selected `PromptInput`,
configuration and fallback status. Gold is only used offline for retention audits.

The first keyword-only train audit dropped numeric memory diagnostics and useful
cross-stream stdout context. Structured-diagnostic and boundary retention were
added based on train observations before freezing this policy. Validation is an
input audit, not a basis for claiming model-quality improvement.

## Integration and evaluation

The four arms are full/selected original JSON and full/selected grouped evidence.
System instructions, model revision, decoding and original gold categories stay
fixed. The runner rotates the starting arm per incident; 50 cases produce 12 or
13 occurrences per position. It captures all four inputs/messages and selection
traces before inference. Source/configuration hashes identify the policy.

The runtime passes selected input to both generation and reference validation.
Per-arm `inputs.jsonl` is the reference/review context, with original gold category
and only gold excerpts still present in that context. Its checksum is recorded in
that arm's manifest; raw responses are re-evaluated against that same file.
Original full labeled inputs remain at the run root, and retention always uses
original gold. This prevents citing a dropped observation from passing validation
or hiding retention loss by shrinking the gold denominator. Warmup input hashes
likewise describe each arm's actual visible train context.

Selection time is included in selected-arm latency and recorded separately.
Single-pass timings remain distinct from repeated cold/warm benchmarks. Full-N
invalid/missing rules, unfilled factual-review worksheets and null reviewed rates
remain unchanged. Existing published Phase 0/format archives stay untouched.

## Acceptance and current corpus limitation

Unit/integration checks must cover diagnostic anchors, structured signals,
container/attempt/source isolation, window boundaries, ambiguity, full fallback,
unchanged contents/order, dropped-reference rejection and four-arm artifact/hash
consistency. Frozen train and validation audits report every dropped gold excerpt
without silently adjusting the selector to test labels.

The conservative policy retains every observation in the current train/validation
corpus: most long-input distractors are metadata and diagnostic streams are sparse.
Thus full and selected message bytes match within each format on these splits.
Running a new 200-prediction comparison would repeat the same model inputs.
This implementation step therefore records CPU audits and a separate functional
GPU probe, without claiming a compression or accuracy improvement on frozen v1.

The probe chooses the lowest-ID train input without consulting labels, appends
eight routine log observations in a separate stream and verifies that six interior
observations are removed. It runs full/selected original JSON through the pinned
runtime and records actual token counts, raw responses and selection timing.
This augmented fixture is explicitly separate from frozen data, has no quality
metrics and is not a latency benchmark. No production repair or cluster access.

```bash
make context-audit
make context-smoke
# Full four-arm validation command, available for the measurement step:
make context-run
```

Outputs require fresh directories. Actual corpus compression would require a
separately versioned metadata/stream-retention policy. Final format selection,
factual review and locked test confirmation remain later Phase 1 work; disclose
existing Phase 0/UI test visibility when interpreting any eventual confirmation.
