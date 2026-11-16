# Abstention dataset v2 candidate

This is a separate, fictional supplement for correcting unsupported failure claims.
Frozen v1, its split assignments, and its published results are unchanged.
Nothing here is a production-log export. These candidate bytes were subsequently
locked for the completed [v2 training experiment](../../experiments/ABSTENTION_V2_REPORT.md);
the manifest retains its original candidate status as preparation provenance.

| Split | Records | Failure examples | Abstention examples | Scenarios |
| --- | ---: | ---: | ---: | ---: |
| Train | 50 | 30 | 20 | 26 |
| Validation | 36 | 18 | 18 | 12 |
| Test | 36 | 18 | 18 | 12 |

The new material contains 36 authored scenarios: one per split for each of six
failure categories and six abstention families. Each has baseline, reordered, and
noisy views, kept together in one split. These are 108 related views, not 108
independent incidents. Training also replays exactly the 14 original v1 **train**
baselines, including its two insufficient-evidence cases. No v1 validation/test
record is replayed. The train abstention share is 40%, versus 4% in frozen v1.

Abstention families are a running/ready service (including old startup logs), a
successfully completed Job, a recovered current attempt, a failure in an unrelated
container, missing diagnostics, and an unspecified target among multiple failures.
The first four account for 12 no-established-current-target-failure views per
evaluation split. The remaining six views cover missing/ambiguous evidence.

They all use the existing `insufficient_evidence` category with `uncertain=true`:
this declines to assign a supported failure cause, rather than asserting complete
application health. All six genuine failure categories remain represented.
`train-targets.jsonl` contains train-only supervision with bounded explanations and
read-only checks; validation/test gold stays in their Incident records.

## Files and integrity

- `v2/baselines.jsonl`: all 36 newly authored scenarios, including evaluation gold.
- `v2/train.jsonl`, `validation.jsonl`, `test.jsonl`: isolated splits.
- `v2/incidents.jsonl`: combined 122 records.
- `v2/train-targets.jsonl`: 50 strict Prediction answers for training only.
- `v2/manifest.json`: seed, source/replay identities, counts, and file hashes.
- `v2/reproduction/`: builder and contract source snapshots. Rebuilding also requires
  the checkout and the unchanged frozen v1 input; this is not a standalone environment.

Manifest SHA256:
`845ca768633402dca615a866d2148c620da75687d2260100cbab5e5773768b27`.

```bash
make abstention-verify
# New output only; never overwrite the delivered candidate:
make abstention-data ABSTENTION_DATA_DIR=/tmp/logmind-abstention-v2
# Optional offline tokenizer audit; requires cached model tokenizer/model extra:
make abstention-token-audit
```

The Make targets retain the installed environment with `--no-sync`; run project
setup first. The seed-42 build is byte-reproducible. Changed seeds produce a new
candidate with a different manifest; supply its own pin when verifying it.

## Review and evaluation boundaries

Codex authored and reviewed the synthetic definitions and evidence under the
owner's existing delegated review authorization. This is not independent human
review or live fault replay. See the [data review report](../../experiments/ABSTENTION_V2_DATA_REPORT.md).
Scenario identities and views are isolated, but diagnostic families and templates
are shared across splits; this is not mechanism-disjoint generalization. Codex
has inspected evaluation gold during authoring/review. No model inference ran
during preparation; the subsequent locked v2 experiment
evaluated validation and test as documented in its report. Do not call it blinded.

The v2 experiment locked its training protocol and executable sources before
gradients and selected its checkpoint using validation only. For future experiments,
test once after selection
and adapter hashing; do not tune on its failures. Report raw-model false alarms,
abstentions, genuine-failure accuracy, validity, and scenario-level results.
Report the application evidence screen separately so it cannot conceal model errors.
