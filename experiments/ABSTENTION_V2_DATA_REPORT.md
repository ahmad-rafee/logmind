# Abstention v2 data preparation

Prepared and reviewed by Codex on 2026-11-15 under the owner's delegated synthetic
review authorization. This is agent review, not independent human approval.
Dataset status is **candidate**, pending a new execution/scientific protocol lock.
No training, adapter selection, or model inference occurred in this preparation.

The triggering live behavior was an unsupported crash/scheduling claim for a
Running, ready container. Frozen v1 has 48 failure and two missing-diagnostic
training records, with no explicit normal-operation examples. The new candidate
addresses that imbalance without altering v1. Production identifiers, logs, and
credentials were not copied into this dataset.

The [candidate guide](../data/abstention/README.md) describes all artifacts and
counts: 50 train, 36 validation, 36 test; 36 new scenarios with three views each,
plus 14 unchanged v1 train baselines. Training has 20 abstentions and 30 failures;
each evaluation split has 18 of each. Scenario groups stay within one split.
Families are shared across splits and related views are not independent samples.
Authoring/review exposed evaluation gold to Codex; evaluation is not blinded or
independent production validation. No target-model validation/test predictions
have been produced for this candidate.

## Review record

Each row below covers three separately identified baseline scenarios, one per split
(`a2-train-*`, `a2-validation-*`, `a2-test-*`). Reordered/noisy views preserve the
same gold claim and evidence excerpts. New supervision remains train-only.

| Scenario suffix | Review and acceptance boundary for all three baselines |
| --- | --- |
| container_crash | Matching nonzero current exit and permission/CLI/loader diagnostics support failed startup. Job ownership and restartPolicy Never explain Failed phase with zero restarts. No unseen configuration history is asserted. |
| oom_killed | Explicit current OOMKilled termination supports the class; no leak or allocation mechanism is invented. Job/Never lifecycle is explicit. |
| image_pull_failure | Current image-pull waiting state and selected-container event report forbidden/absent-manifest/expired-certificate responses. No credentials or deeper registry configuration cause is inferred. |
| probe_failure | Current unready state plus readiness/startup/liveness failure event supports probe failure. Application/network causes are withheld. |
| missing_config | A required optional=false reference plus missing ConfigMap/Secret object/key event supports unavailable configuration. No Secret values or deletion explanation are supplied. |
| scheduling_failure | Unscheduled Pending status and scheduler ephemeral-storage/taint/host-port diagnostic support the bounded scheduler claim. No unsupported node capacity details are added. |
| running_service | Current Running/ready status and successful startup/normal-operation logs establish no supplied current failure; old startup timestamps are included. Whole-application health is not claimed. |
| completed_job | Completed, exit 0, Succeeded and Job/Never ownership support successful completion. ready=false and absence of a running process do not imply failure. |
| recovered_attempt | Selected attempt 1 is Running/ready; the earlier OOM/Error termination is explicitly historical attempt 0. It cannot establish current failure. |
| unrelated_container | api is explicitly selected and Running/ready; worker's OOM remains attributed to worker. The workload inventory includes both containers. |
| missing_diagnostics | Pending alone is insufficient; scheduling/container diagnostics are absent. No cause is guessed. |
| unspecified_target | Two containers show distinct failures and selection is absent. Gold abstains instead of choosing a container implicitly. |

- [x] Review all 36 baselines for supplied evidence, target scope, and bounded gold claims. <!-- Completed 2026-11-15: Codex inspected definitions and rendered baseline labels/roots, including lifecycle and cross-container consistency. This is same-agent synthetic review. -->
- [x] Validate strict schemas, evidence excerpts, split/scenario isolation, deterministic views, replay identities, and train-only targets. <!-- Completed 2026-11-15: automated candidate checks and focused dataset tests passed. -->
- [x] Audit all 50 training sequences with the pinned tokenizer, without model weights. <!-- Completed 2026-11-15: maximum sequence 1718 tokens and completion including EOS 177 tokens; no truncation, gradients, or inference. -->
- [ ] Lock a new training/evaluation protocol and executable sources.
- [ ] Train/select a new adapter on train/validation, then evaluate held-out scenarios.

## Token and integrity evidence

[Train-only tokenizer audit](ABSTENTION_V2_TOKEN_AUDIT.json) uses tokenizer revision
`70d244cc86ccca08cf5af4e1e306ecf908b1ad5e` and unchanged zero-shot input construction.
All 50 train sequences fit the prior 8192-token training and 512-token completion
limits. This establishes length compatibility, not that the old locked runner can
consume the new dataset; it intentionally accepts only v1.

Candidate manifest SHA256:
`845ca768633402dca615a866d2148c620da75687d2260100cbab5e5773768b27`.
The builder preserves original v1 manifest pin
`c60c7ebcdbcee390c571627dc1e2b444eb380e6197f64304eb42bc3d17b04d87`
and records the exact original train-file checksum and replay IDs.

## Next experiment requirements

Measure raw model outputs first, with original epoch-2 adapter as a control, and
report structured-decoder/application-screen behavior as distinct conditions.
Validation selection must account for both false alarms and genuine failure
accuracy; an adapter that always abstains is not an improvement. Report normal/
recovered/unrelated-target false alarms separately from missing/ambiguous-evidence
abstentions, plus per-class failure accuracy and invalid-output rate. Show both
all-view counts and baseline/scenario-level results to expose repeated templates.
Review factual support separately from format or category correctness. None of
these unmeasured outcomes is claimed by this preparation report.

Verification completed: 352 tests pass; Ruff and formatting checks pass; wheel and
source distribution build successfully. A fresh temporary regeneration matches
the delivered manifest pin exactly, and frozen v1 integrity still verifies.
