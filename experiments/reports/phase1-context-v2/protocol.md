# Phase 1: context-v2 workload-note filtering

Policy fixed on 2026-11-13 before the final validation/token audit.
Configuration: `configs/phase1-context-v2.json`. This step implements and audits
input reduction; no new diagnosis inference, factual review or test evaluation.

## Policy

Default `SelectorConfig()` remains context-v1. Context-v2 adds one exception to
its metadata protection. A metadata observation is eligible for removal only when:

1. Its exact source is `supplied_workload_notes` and its only detail fields are
   `source` and `note`.
2. `note` is a string matching one of five complete, anchored prose forms:
   documentation team/handbook edition, display theme/translation catalogue,
   documentation index section, help-page formatting/maintainer, or diagram
   palette/handbook edition. The versioned expressions live in the selector,
   independently from the generator; variable slots have restricted word/number
   syntax. Additional prose, unknown patterns and arbitrary substring matches
   do not qualify.
3. The full displayed text is exactly `Workload note N: <note>`, N positive.
4. Its text has no recognized diagnostic signal. Other structured fields,
   identities, configuration values, required/optional flags, target-selection
   fields, warnings or inconsistent displayed/detail text keep the metadata.

All v1 termination/status anchors, other metadata, structured diagnostics,
warning/error signals, stream boundaries, same-stream neighbors and full-input
fallback remain. If the input contains only removable notes and no anchors or
signals, fallback retains the full input rather than returning an empty snapshot.
Retained observations preserve IDs, text, details and order. The selector accepts
PromptInput only, with no labels, evidence annotations or diagnosis inference.
Every drop records `non_diagnostic_workload_note`.

The allowlist targets explicit synthetic documentation/display distractors in
this corpus. It is not a semantic irrelevance classifier, a general metadata
cleaner, or evidence of production-cluster compression quality. Unknown prose is
protected; version the policy again if expanding its scope.

## Experiment wiring and audit

`phase1-context-v2` has four arms: original/grouped full input and
`selected-v2-zero-shot-v1` / `selected-v2-grouped-evidence-v1`. V1 arm names and
configuration retain their behavior. System instructions, model revision and
generation settings stay fixed. The existing runtime passes selected input to
parsing, and offline evaluation uses per-arm visible-context inputs and checksums.
Original full gold is always the retention denominator. The prepared run stores
original inputs, per-arm evaluator inputs/messages, selection decisions, source
copies/hashes and fixed configs before token counting or inference.

Audit all 50 train and all 50 validation inputs, separately. Report retained
observations, changed cases and retained original gold excerpts. Investigate any
retention loss on development data before claiming a useful reduction. Test
inference remains rejected; prior Phase 0/UI test visibility remains disclosed.

`phase1-tokens` checks captured sources, input/config hashes and per-case message
hashes before loading the pinned cached tokenizer. It applies the runtime's
chat-template flags (generation prompt, thinking disabled), then tokenizes with
no additional special tokens. It counts complete system/user input tokens on
CPU, loads no model weights, generates no predictions and measures no inference
latency. Report per-case counts and aggregate min/median/max/totals per arm.
Existing token-audit files cannot be overwritten. Retained evidence is input
coverage, not a factual-support or hallucination metric.

```bash
make context-v2-audit
make context-v2-tokens
# Available after reviewing the input audit, for a separate validation comparison:
make context-v2-run
```

Use fresh output directories for reruns. Train audit uses `phase1-audit --split
train --experiment experiments/configs/phase1-context-v2.json`; count its tokens
with `phase1-tokens --run <prepared directory>`.

Model-quality/validity comparison, factual review and latency evaluation follow
this input audit. No final format is selected here. Lock final configurations
before any new test confirmation and preserve all existing archives.
