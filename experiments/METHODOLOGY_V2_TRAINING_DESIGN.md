# Methodology v2 training design (DRAFT, stage 1)

Status: **draft for review; nothing trained and no model inference run**. Companion to
`METHODOLOGY_V2_PROTOCOL.md` (task, split r2, baselines). Everything below was measured on the
development strata only (train, U-val, S-val); the test strata are untouched.

## What stage 1 claims

A 1.7B instruction model, adapted with LoRA on the 290-case train stratum, can pick the right root
cause **from a menu of definitions** for (a) seen types on unseen fault targets (S) and (b) unseen
types whose siblings it has seen (U). Stage 1 predicts the root cause only. It does not claim grounded
explanations or evidence citation (see D8) and does not train abstention (D4 is not built).

## Prompt and training data

- **Examples:** the 290 train-stratum cases only. S-val, S-test, U-val and U-test cases never enter
  training or training menus.
- **Prompt:** system instruction, then `MENU:` (type name plus one-sentence definition per line), then
  `INCIDENT:` (the view as JSON). Implemented in `src/logmind/cloudops_prompt.py`
  (`cloudops-menu-stage1-v1`). The target is
  `{"incident_id": ..., "root_cause": <menu name>, "uncertain": false}`; category is derived from the menu,
  not generated.
- **Leakage rule (the key design choice).** Training menus contain **train types only**, so a held-out
  type's name and definition never appear in a training prompt. The alternative, a full 48-entry menu in
  training, would show held-out types as distractors that are never correct and teach a prior against
  exactly the answers the test asks for. Enforced by `tests/test_cloudops_prompt.py` and an assertion in
  `scripts/cloudops_prompt_lengths.py` over every training prompt and target.
- **Menu variation:** each training example gets the gold type plus 7 to 19 random other train types,
  shuffled, with the order re-drawn each epoch, so the model must read definitions instead of memorising a
  fixed list or position. Evaluation menus list all 48 types, shuffled with a seed derived from the case.
- **Known shift:** training menus (8 to 20 entries, all seen types) differ from the evaluation menu (48
  entries, 17 never seen in training). This is inherent to the zero-shot-from-definition test; the
  diagnostic below measures how much of it the model resists.
- **Balance:** the train stratum is skewed (Scheduling 67, Code 74, Admission 40, Performance 12). No
  reweighting in the first run; per-type results are required so that skew is visible.

## Arms and evaluation

All arms see the same view and, where applicable, the same full menu.

| Arm | Description | Role |
| --- | --- | --- |
| Chance and lexical retrieval | `scripts/cloudops_retrieval_baseline.py` (dev: acc@1 0.294, @3 0.414) | floor, no model |
| Coarse rules | `scripts/cloudops_trivial_baseline.py --extended` (coarse macro-F1 0.810) | coarse reference only |
| Base model, zero-shot | Qwen3-1.7B with the full menu, no adapter | what adaptation adds |
| LoRA stage 1 | adapter trained as above | the system under test |

Headline on the final run: fine-grained accuracy@1 on U-test and on S-test, reported separately, with
per-type and per-category tables and root-cause-clustered intervals. Diagnostics: JSON validity; derived
coarse-category accuracy; and the **seen-type confusion rate**, the share of U cases whose prediction lands
on a type seen in training. A high confusion rate with low U accuracy would show the model memorised
training labels instead of reading definitions. Model selection (epoch, any prompt change) uses U-val and
S-val only; U-val is 73 cases from 7 types and S-val is 24 cases, so selection will be noisy and the
protocol must not over-tune to it.

## Feasibility, measured and unmeasured

Measured (`scripts/cloudops_prompt_lengths.py`, pinned Qwen3 tokenizer, chat template, completion
included):

| Arm | n | median | p90 | max | within 8,192 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Train (sampled train-types menu) | 290 | 5,642 | 10,351 | 22,852 | 82% |
| Dev eval (full 48-type menu) | 101 | 7,099 | 10,309 | 16,171 | 63% |

For comparison v1's longest training sequence was 4,362 tokens (BF16 LoRA, 4.85 GiB allocated peak,
1.76 GiB headroom on an 8 GiB laptop GPU that already had about 3 GiB in use). **Whether a 6k to 8k
sequence trains in memory here is not measured** and is gate G1.

**Overlength cannot simply be rejected.** v1 rejected examples above its ceiling. Here that would drop
12 of 21 Infrastructure, 7 of 12 Performance, 7 of 25 Startup, 14 of 67 Scheduling and 7 of 74 Code
training cases, while keeping every Service_Routing case. The long views come from categories where many
pods look abnormal at once (more `describe` text and events). A rejection ceiling would remove most
Infrastructure and Performance training data and bias the model toward the categories that survive.

## Gates before any training run

- **G1 Memory probe:** a disposable-step BF16 LoRA probe at the chosen ceiling on this GPU (as in
  `PHASE2_MEMORY_PROTOCOL.md`), recording allocated/reserved peak and headroom, with gradient
  checkpointing and prompt-masked logits (only completion positions). If a 6,144 or 8,192-token ceiling
  does not fit, the budget below must be tighter.
- **G2 Budgeted view:** replace the unbounded view with per-component token budgets (fewer described pods,
  capped events and log patterns, dropping low-information `describe` sections), targeting a ceiling that
  keeps at least 95% of every category. Validate with `scripts/cloudops_view_coverage.py`: milestone
  coverage must not fall, and the trivial and retrieval baselines must not move materially. This is the
  Phase 1 context-selection question again (v1 found token savings without an accuracy gain), so the
  budget must be justified on dev data, not assumed to be free.
- **G3 Inference cost:** latency and memory of 7k-token full-menu inference on the base model, since the
  evaluation menu adds about 1.6k tokens.
- **G4 Base-model arm first:** run the untrained base model with the full menu on U-val and S-val. If it
  already beats retrieval comfortably, the adapter's value is small; if it collapses to invalid JSON, the
  prompt needs work before any adapter is trained.

## Recipe (proposed defaults, not yet run)

Reuse v1's BF16 LoRA settings (rank 8, alpha 16, dropout 0.05, all attention and MLP projections, batch 1
with accumulation 4, gradient clipping 1.0, non-reentrant checkpointing, seed 42), prompt-masked loss on
the completion only, and 2 or 3 epochs with the best epoch chosen on U-val plus S-val. Single seed first;
report that variance across seeds is unmeasured.

## Risks and limits

- Only 290 training cases; the first run may not beat the base model, and that is an acceptable result to
  report.
- The authored `code_*` descriptions and the uneven description lengths can make some types easier; read
  per-type tables, not the average.
- Even with held-out types excluded from training menus, the model may still prefer familiar types
  (the confusion diagnostic exists for this).
- The S stratum can only cover 12 of 31 train types, and U tests unseen variants of known mechanisms, not
  novel ones.
- One seed, one tiny validation set, then a single test pass: the final numbers will carry wide intervals.

## Decisions

- **D8 (open, recommended: stage the targets)** Stage 1 trains root cause only. Evidence IDs and
  explanations have no gold in Cloud-OpsBench. Stage 2 can derive weak evidence labels from milestone
  evidence patterns and the view, validated on a manually reviewed sample before use as targets. Until
  then the evidence-grounding claim is not tested for v2.
- **D9 (open, recommended: budgeted view)** Handle length by token budgets per view component, not by
  rejecting overlength examples (G2).
- **D10 (open)** Whether to include a category-given evaluation menu (only types of the gold category) as
  a secondary arm; it tests definition reading without the coarse-category step.
- **D11 (open)** Abstention training data (D4) must exist before any claim about hedging; stage 1 leaves
  `insufficient_evidence` available in the prompt but supplies no training examples for it, so the adapter
  may never use it.
