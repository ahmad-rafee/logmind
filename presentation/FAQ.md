# Presenter Q&A

**What is the central research question?**
Can a small language model diagnose Kubernetes failures without inventing problems
when evidence is insufficient? The four questions concern adaptation, factual
reliability, appropriate abstention, and costs/remaining limitations. The staging
failure motivates the talk, but was observed after Study A; slide order is thematic.

**Is this a formal selective-prediction or calibration study?**
Abstention is an explicit output category with uncertainty, evaluated alongside
failure detection. No calibrated probabilities, risk-coverage curve, or formal
selective-risk guarantee was measured. Use “supported selective diagnosis” as
the objective, not a claim of demonstrated calibration.

**What is the contribution?**
A local, read-only snapshot-to-diagnosis workflow with scoped observations,
strict raw-output records, versioned experiments, and an explicit abstention path.
The work also shows where adaptation, format validation, and category checks fall
short of verifying an explanation.

**Are 82% and 97% directly comparable?**
No. Study A measured 25/50 base and 41/50 original LoRA on v1. Study B measured
14/36 base, 18/36 original LoRA, and 35/36 v2 on a new dataset. The matched Study B
comparison is 18/36 → 35/36, not 41/50 → 35/36 on one test set.

**Why were rules at 100%?**
The original authored corpus contains explicit diagnostic signatures covered by
the rules. That is a strong comparator on that corpus, not universal Kubernetes
coverage. The deck does not claim that v2 beats rules or that rules cover all
independent operational scenarios.

**Why use LoRA?**
It trains low-rank A and B while the base W stays frozen: W' = W + (alpha/r)BA.
These runs used a BF16 Qwen3-1.7B base, FP32 adapters, rank 8, alpha 16 and dropout
.05. Only 8,716,288 adapter parameters trained. Three epochs comprised 39 updates.
The full runtime and exact model revision are locked in the experiment archives.

**What changed in v2?**
Training has 20 abstentions out of 50 instead of two. It includes normal services,
completed Jobs, recovered attempts, unrelated-container errors, missing evidence
and absent target selection, alongside genuine failures and train-only v1 replay.
Targets are shorter and selection balances failures with abstentions. The new
adapter starts from the base; it does not continue the original adapter. These
changes and selected epoch differences prevent a data-only causal claim.

**How do you avoid an always-abstaining model?**
Selection maximizes the lower of correct failure and correct uncertain-abstention
counts, then total correct, validity and earlier epoch. Epoch 1's 0/18 failures
lost to epoch 3's 17/18. Confirmation required failure retention, absolute floors,
fewer normal-target abstention failures, and no increase in invalid outputs.

**Why epoch 2 in one study and epoch 3 in the other?**
Study A selected epoch 2 on original validation accuracy: 41/50 versus epoch 3's
40/50. Study B selected epoch 3 on the new balanced validation rule: 17/18 failures
and 18/18 abstentions. Both selections and adapter hashes were fixed before their
respective final confirmation runs. Old and new selected update counts differ.

**Why is one v2 answer still incorrect?**
It copied an incident ID incorrectly. All 36 responses parsed as JSON and matched
the field schema, but only 35 passed references. The model's scheduling category
was appropriate; the reference failure still counts wrong. No repair or retry was
used to improve the research score.

**Do JSON constraints solve factual errors?**
No. They constrain syntax, fields and supplied IDs. The application screen checks
minimum category evidence for the selected target/attempt and keeps raw output.
Neither verifies every sentence. Study B's primary scores used neither JSON token
filtering nor application overrides; the UI demo uses a separate serving mode.

**Does zero false failure claims mean the model is reliable in production?**
No. V2 made zero valid failure claims on 12 normal/recovered/unrelated-target test
views, representing only four related baseline scenarios. Both datasets are
synthetic with shared families and same-author gold visibility. V2 regression
performance on original v1 was not measured. Independent scenarios are still needed.

**What did factual review find?**
Study A's original stratified sample flagged unsupported claims in 8/14 base and
8/14 LoRA outputs. Study B's supplementary all-baseline sample flagged 9/12 base,
7/12 original LoRA and 2/12 v2 outputs. Different samples mean no direct 8/14 →
2/12 population comparison. One Codex agent reviewed them, not independent humans.
The two residual v2 errors deny a supplied restart and time-aligned diagnostics.

**Is the held-out test blinded?**
No. Scenario identities and views are isolated, but families/templates overlap.
Original v1 test had prior phase/UI visibility; Codex inspected v2 gold during
synthetic authoring/review. The Qwen training process used train targets only,
and no test inference occurred before checkpoint selection. This is a controlled
scenario-held-out experiment with explicit limits, not independent field validation.

**Was LoRA faster or smaller?**
The original unmerged adapter was slower in the measured configuration: warm
median/p95 10.96/14.96 seconds base versus 21.41/46.66 LoRA. Warm arms were blocked
in base-then-adapter order, with host/cache/output-length confounds. V2 has no
matched cold/warm speed benchmark. Its incidental timings cannot establish a
speedup. Quantization and adapter merging remain separate future experiments.

**What can the audience see in the demo?**
The saved staging replay now returns insufficient_evidence with uncertain=true
and status/log citations. It is a model abstention, not a hidden replacement by
rules. A character-bound notification exposes the clipped explanation ending.
The replay is unscored and the captured status is not a current-health guarantee.
See [DEMO.md](DEMO.md) for the 75-second path and offline fallback.

**Can this be reproduced?**
Raw outputs, reviews, source/data/dependency hashes, selection and tensor pins are
archived. Captured-source CPU analysis reproduced the metrics exactly. Tensors
are retained locally outside Git and must be restored for inference and some
integrity checks. Work in a writable snapshot copy, never inside sealed archives.

**What comes next?**
Broader independently collected or controlled-cluster scenarios, independent
human factual review, and regression checks. Evaluate quantization separately
before combining it with adaptation or context selection. No production rollout
or Phase 3 quantization result is claimed.
