# Context-v2: metadata-filtering input audit

Completed 2026-11-13. The [fixed protocol](PHASE1_CONTEXT_V2_PROTOCOL.md) defines
`context-v2`, a narrow extension to the conservative v1 selector. It removes only
allowlisted documentation/display workload notes. **Validation retains every gold
evidence excerpt while reducing total model input tokens by 35.64% in original
JSON and 33.94% in grouped format.** No new diagnosis inference was run here;
accuracy, factual-support and latency effects remain unmeasured.

## Policy and limits

Drop eligibility requires metadata kind, exact `supplied_workload_notes` source,
only source/note detail fields, a complete allowlisted prose form, matching full
`Workload note N: <note>` text and no diagnostic signal. The five forms describe
documentation ownership/handbooks, display preferences, index sections, help-page
formatting, or diagram palettes. Unknown prose/source, extra fields, target
identity, configuration, warnings or mismatched text remain protected. If the
snapshot contains only eligible notes and no diagnostic anchors/signals, the
existing full-input fallback keeps it intact.

Other v1 retention rules remain: status/termination/other metadata, structured
numeric diagnostics, warning/error signals, stream boundaries and nearby context.
Retained IDs, text, details and input order are unchanged. No labels enter the
selector, no diagnosis is inferred and no individual text is truncated. Each
removed note has an explicit `non_diagnostic_workload_note` decision.

This policy recognizes known synthetic documentation/display distractors. It does
not establish general semantic irrelevance or production-cluster compression
quality. The patterns are independently versioned in the selector rather than
imported from the generator; changes require a new audited policy version.

## Original-gold retention

| Split | Cases / scenarios | Observations retained | Original gold excerpts retained | Changed cases |
| --- | ---: | ---: | ---: | ---: |
| Train | 50 / 14 | 246 / 668 | 166 / 166 | 24 / 50 |
| Validation | 50 / 14 | 242 / 659 | 166 / 166 | 24 / 50 |

Both selected formats use the same retained observations. Gold retention uses
all original excerpts, including any that would have been dropped; it never uses
the reduced per-arm evidence list as its denominator. Input coverage does not
prove generated claims will be supported. The original release and test inputs
remain unchanged; only train/validation were audited.

## Actual input tokens

The pinned cached Qwen3-1.7B tokenizer revision
`70d244cc86ccca08cf5af4e1e306ecf908b1ad5e` counted complete system/user chat inputs
with the runtime's generation marker, thinking disabled and no extra special
tokens. This ran on CPU without model weights, generation or network downloads.

| Split | Format | Full total | Selected total | Total reduction | Median per case | Maximum per case |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Train | zero-shot-v1 | 88,330 | 56,433 | 36.11% | 1299 → 1167 | 3984 → 1545 |
| Train | grouped-evidence-v1 | 85,363 | 55,994 | 34.40% | 1277 → 1151 | 3777 → 1527 |
| Validation | zero-shot-v1 | 88,646 | 57,052 | 35.64% | 1307.5 → 1152.5 | 4179 → 1744 |
| Validation | grouped-evidence-v1 | 85,731 | 56,636 | 33.94% | 1301.5 → 1138 | 3966 → 1724 |

Reduction percentages compare totals across all 50 inputs, not just changed or
long cases. Full-input validation counts matched every one of the **100 archived
GPU token measurements** from the earlier format comparison. All per-case counts
and min/median/max/totals are in the [audit archive](reports/phase1-context-v2/).
Token savings do not establish inference speed, accuracy or factual support.

## Integration, reproduction and next step

Default `SelectorConfig()` and old selected arm names continue to use v1. The
new `phase1-context-v2.json` config uses distinct `selected-v2-*` arm names in the
existing four-arm runner. Selection, prompt formatting, runtime reference checks,
per-arm evaluator inputs/checksums and decision traces use the same v2 policy.
Selected outputs cannot validly cite dropped observations. Original category
labels remain fixed for eventual full-N scoring.

```bash
make context-v2-audit CONTEXT_V2_AUDIT_DIR=experiments/runs/my-v2-audit
make context-v2-tokens CONTEXT_V2_AUDIT_DIR=experiments/runs/my-v2-audit
# Train audit, separately:
uv run --locked logmind phase1-audit --split train \
  --experiment experiments/configs/phase1-context-v2.json \
  --output experiments/runs/my-v2-train-audit
uv run --locked --extra model logmind phase1-tokens \
  --run experiments/runs/my-v2-train-audit
# Next step: matched validation inference, not performed by this input audit:
make context-v2-run CONTEXT_V2_RUN_DIR=experiments/runs/my-v2-validation
(cd experiments/reports/phase1-context-v2 && sha256sum --check SHA256SUMS)
```

Representation/retention audit uses core dependencies only. Actual token counting
uses the optional pinned tokenizer runtime and its cached files, with no CUDA
requirement. New output directories are required and token-audit files cannot be
overwritten. Source/config/input/message hashes are checked before counting.

Next: run the matched four-arm validation inference comparison and review factual
support, then select and lock final configurations before test confirmation.
Prior Phase 0/UI test visibility still applies. No final format is selected here.

Validation: **285 tests passed**, Ruff lint/format checks and source/wheel builds
passed. Coverage includes all five note forms, unknown/extra-field/diagnostic
metadata protection, fallback, gold isolation, selected formatting and full-N
runner artifacts, token-audit integrity/runtime flags and exact v1 decision
regression against both archived development splits. The representation audit
passed without Torch, Transformers or FastAPI installed. All three prior archive
inventories and seven Phase 0 source/configuration pins verified unchanged.

The new archive has 30 checksummed files. Source/config plans precede
token counting; dependency/protocol/supplemental files were packaged afterward.
SHA256SUMS SHA-256 pin:

```text
01df4fef3831b4443fe698c3dc040f9d5b42865b97df309f1e87ff8c3965a943
```
