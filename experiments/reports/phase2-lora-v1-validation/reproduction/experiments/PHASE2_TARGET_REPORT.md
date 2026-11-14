# Phase 2 train supervision audit: gold-excerpts-v2

Completed 2026-11-14. All **50 train targets / 14 scenarios** passed strict schema,
reference, evidence-preservation and completion-budget checks, followed by complete
single-agent factual/read-only-check review. No inference or gradients were run.

The pilot's longest answer repeated the root-cause sentence in its explanation.
V2 keeps that sentence in `root_cause` and uses only the existing literal cited
excerpts in `explanation`. All other fields, every excerpt, every original prompt
and the model's **512-token generation cap** stay unchanged. No input or answer is
truncated. Maximum completion length including EOS falls **514 → 484 tokens**;
maximum full training sequence falls **4362 → 4327 tokens**. Every revised target
is no longer than its pilot counterpart, so this change does not increase the
sequence/logit dimensions measured in the memory pilot. It does not establish a
device-memory guarantee across all rows.

The specific over-budget wording variant `case-a1b16cfc76e03b263e8e34e3`
(`schedule-02`) is now 484 completion tokens, 1279 prompt tokens and 1763 total.
Its full node-allocation excerpt is preserved, including CPU/memory numbers,
labels, taints and the complete-node-snapshot qualification.

## Factual and read-only review

Codex reviewed baseline observations and metadata for all 14 train scenarios and
their variant changes, then completed a target-specific worksheet for every row.
Mechanical checks establish that baseline observation IDs/structured details,
root causes and expected checks remain present across variants; framing changes
and added benign metadata are recorded per row. Gold excerpts were verified in
each row's actual observations. The following scope distinctions were retained:

- Migration errors establish the selected one-shot failure, not repeated crashes.
- Registry 401 establishes rejected authentication, not missing credential objects
  or a proven underlying credential defect; object presence alone is insufficient.
- OOM-only evidence does not establish a leak or configured-limit breach. The
  cache-growth scenario separately supplies same-attempt allocation/cgroup facts.
- Readiness failure makes a running container unready; liveness evidence separately
  supports a probe-triggered shutdown/restart mechanism. The target does not claim
  a new attempt is already running when status awaits restart.
- Scheduling conclusions compare requests with requested-capacity headroom, not
  sampled utilization or unexplained node pressure.
- Both train ambiguity cases lack diagnostics and correctly abstain. Train has
  **no target-ambiguity examples**; do not imply coverage of every ambiguity group.
- Checks inspect supplied snapshots, references, catalogue/history and diagnostics;
  they do not execute repairs, display credentials or disable security controls.

All **50/50** targets were approved with case notes. This is one agent's assessment
of correlated synthetic supervision, not independent human review or a measured
model hallucination rate. It cannot prove training generalization. Original gold
and frozen data were not edited. The pilot v1 targets/results remain archived.

## Artifacts and validation

[Raw audit and review archive](reports/phase2-targets-v2/) contains exact target
text and token IDs/counts, prompt/target hashes, the untouched unfilled review
worksheet, completed reviews, validated review summary, variant invariants and
target/input/dependency source snapshots. The original mechanical audit keeps its
pending-review marker; approval lives in the separate validated review summary.
The SHA256 of the archive's 16-entry `SHA256SUMS` is:

`2551efc76634e378864e21720faab9cd64e8adafc01c585e4e26a714899d3ef7`

Recreate with `make training-target-audit TRAINING_TARGET_AUDIT_DIR=<fresh-path>`
using the pinned cached tokenizer. This command produces an unreviewed worksheet;
it does not automatically approve facts. `summarize_target_reviews` requires every
case once, unchanged context/target identity, explicit approvals and reviewer notes.

All **297 tests** passed, including preservation of non-explanation fields and all
excerpts, non-train rejection, over-budget rejection without truncation, and review
completeness/context/approval guards. Ruff lint/format and wheel/source builds pass.
Next: lock training epochs, checkpoint selection and final evaluation before full
training. No adapter checkpoint or quality experiment has started.
