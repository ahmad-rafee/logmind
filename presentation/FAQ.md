# Presenter Q&A

**What did LoRA improve?**
The exact supported primary category, scored over all 50 test cases: 25 → 41 correct.
Six-class macro-F1 rose 0.4821 → 0.8839. This is a visible synthetic confirmation
set, not an independent production guarantee.

**Did factual reliability improve?**
The reviewed sample did not establish a gain: unsupported-claim flags were 8/14 in
both arms. One example gets missing_config correct but incorrectly says the
ConfigMap is absent in demo-shared, where the inventory says it exists. Existing
citation IDs do not prove support; another output misattributes note text to IDs.

**Why can accuracy be 82% while only 44/50 outputs are valid?**
Every invalid output counts wrong. All 41 correct cases were valid; six outputs
failed parsing and three other valid outputs had the wrong category. Neither
ambiguity case was correctly abstained on. A 512-token cap remained fixed.

**Why are rules at 100%?**
The authored synthetic corpus contains explicit diagnostic signatures that the
read-only rules cover well. That is a strong result on this corpus, not universal
Kubernetes diagnosis. LoRA did not beat that historical ceiling. Independent,
broader real or controlled-cluster snapshots are needed for a stronger claim.

**Why choose epoch 2?**
All three epochs were planned in advance. Validation correct counts were 17, 41,
40, with base 17. The rule was greatest correct count, then validity, then earliest
epoch. Epoch 2 won before new test generation; no test-based retuning occurred.

**Why BF16 LoRA rather than QLoRA?**
The real train-only memory pilot completed updates on the longest train sequence.
The complete run subsequently used 4.836 GiB peak allocated training memory. No
4-bit training/inference was required or tested; quantization remains Phase 3.

**Was inference faster?**
The observed unmerged adapter was slower. Cold median/p95 were 18.75/21.12 seconds
base versus 29.43/52.05 adapter; warm 10.96/14.96 versus 21.41/46.66. Cold order
alternated; warm arms ran in separate blocks per a documented pre-test amendment.
Output lengths, host/temperature and caches confound causal attribution.

**Why not merge or quantize now?**
Those would change the evaluated configuration. Measure them separately before
combining methods; neither better speed nor unchanged accuracy is established.

**What does “held out” mean here?**
Scenario IDs are disjoint across train, validation and test. However, earlier
phases/reviews/UI already exposed test, and related synthetic variants share
mechanisms and wording. It is not a new blinded holdout or 50 independent trials.

**Who reviewed factual claims?**
One Codex agent. Adapter outputs were reviewed fresh; base judgments were carried
forward only after all 50 raw responses and every immutable field of the 14-case
worksheet matched the earlier reference. This is not independent human review.
Full case notes, provenance and reviewer-interpretation limits are archived.

**Can the result be reproduced?**
Source/data/configuration/dependency/adapter hashes are locked; raw responses and
all benchmarks/reviews are archived. Captured-source CPU reproduction matched all
metrics, reviews and aggregates. Adapter/base tensors are not in Git; exact locally
retained adapter paths and hashes are published and needed for inference.

**Can we demo the new model in the UI?**
Yes. Select **LoRA v2 · structured JSON · abstention trained** in the diagnosis workspace.
This mode adds constrained decoding and differs from the original research decoder.
The selected adapter is verified before loading. A read-only live Kubernetes
collector can supply previewed pod evidence; see the [showcase guide](../docs/WEB_UI.md).
Live demonstrations are unscored and do not extend the published evaluation.

**Does the live application now catch the healthy-pod false alarm?**
The separate application evidence check rejects the observed unsupported current
crash and scheduling claims and preserves the original model proposal. A passing
category screen still requires factual review. The original adapter remains unchanged; a fresh v2 adapter was subsequently
trained and evaluated separately. Application checks do not change published
model scores.

**What changed with abstention v2?**
The new raw adapter correctly classified 35/36 new synthetic test views versus
18/36 for the original adapter, with 18/18 correct abstentions and 17/18 genuine
failures. The 36 views cover 12 shared-family scenarios, not independent live
incidents. A same-agent review still found unsupported factual claims in 2/12
baseline outputs. The current UI uses this selected adapter with separate JSON
constraints and application checks. See the v2 report; the deck retains the
original experiment rather than substituting these new scores.
