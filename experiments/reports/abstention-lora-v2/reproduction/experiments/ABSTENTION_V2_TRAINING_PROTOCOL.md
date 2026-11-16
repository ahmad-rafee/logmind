# Abstention LoRA v2: protocol before gradients

Locked on 2026-11-16 before any v2 model inference or training. This is a new
experiment; original Phase 0–2 artifacts, data, selected adapter, and scores stay
fixed. Dataset-author review saw synthetic evaluation gold. Neither this test nor
its shared scenario families should be described as blinded or independent real
operations evidence.

## Inputs, supervision, and training

Use candidate manifest SHA256
`845ca768633402dca615a866d2148c620da75687d2260100cbab5e5773768b27`
from data/abstention/v2, with 50 train, 36 validation, and 36 test records. The 14
replayed examples come only from original v1 train baselines. Supervised targets
are the already reviewed train-targets.jsonl (bounded-root-v3), regenerated exactly
with the pinned tokenizer, with native EOS appended. No truncation or packing.
Only train labels contribute gradients. Changes include both dataset composition
and the shorter target explanation format; gains cannot be attributed to healthy
examples alone.

Start a **fresh adapter on the pinned base**, not on the selected original LoRA.
Keep original BF16 base / FP32 unmerged adapters, SDPA, four threads, rank 8,
alpha 16, dropout .05, q/k/v/o/gate/up/down modules, seed 42, AdamW lr .0002,
betas .9/.999, eps 1e-8, weight decay 0, foreach false, clip norm 1, batch size 1,
accumulation 4 with tail group divided by its actual size, three epochs,
non-reentrant checkpointing, and answer-plus-EOS loss only. Fifty examples make
13 updates per epoch (12 groups of four and one of two), 39 updates and 150 visits.
Shuffle each epoch with local Python RNG seed 42 + epoch - 1. Freeze the base;
only FP32 LoRA parameters enter the optimizer.

## Validation and selection

Evaluate every one of the 36 validation views after each epoch. Preserve training
RNG/dropout state across validation. Keep every raw response, parsing/reference
failure, telemetry row, category metrics, and separate application assessment.
Use original zero-shot-v1/full PromptInput, original 512 output-token budget,
16384 input-token limit, greedy decoding, no thinking, no context selection,
no JSON token filtering, no repair, and no application override. Invalid output
is incorrect and stays in every denominator.

After all three epochs, select by the following descending tuple:

1. min(correct failure categories, correct uncertain abstentions), each out of 18;
2. their sum;
3. valid output count;
4. earlier epoch.

An insufficient_evidence answer counts as a correct abstention only when valid
and uncertain=true. Failure category correctness uses the existing category
contract; it does not establish that all explanatory details are correct. This
selection discourages an always-abstaining model. No early stopping, additional
training trials, validation-driven prompt changes, resume, or parameter search.
Recompute summaries from authoritative raw envelopes before checkpoint selection.

Run fresh base and original epoch-2 adapter validation controls after the training
stage. They do not determine new adapter weights or selection. Original adapter
inventory pin is `5117cfb6892993c45e5a48da7b253b6cd8588b0c9dd6454e67cafa51b50f0a49`;
tensor pin is `983d82627e6170508f48430508e6cce5534a8d18452aea4075c90f16195fe125`.

## Confirmation after selection

Write selection.json binding all validation summaries, the selected checkpoint
inventory, and its tensor hash. Only then prepare test.jsonl and a confirmation
lock binding those bytes and the execution lock. Run all 36 test views exactly
once per arm, in separate fresh processes, ordered base, original LoRA, new LoRA.
All arms retain identical original inference settings. Do not tune on test output.
Structured decoding is not a condition in this experiment; the existing showcase
remains a separately configured application.

Report full-N category accuracy and validity, 18-case genuine-failure accuracy,
18-case abstention accuracy, and false failure claims on the 12 normal/recovered/
unrelated-target views separately from missing/ambiguous evidence. Invalid
outputs in that subset must also be shown, not counted as successful abstention.
Also report baseline-only results (12 scenarios, including four normal-target
cases), per-scenario counts, and the shared-family/related-view limitation.
The application category screen is reported separately and never replaces raw
model outputs in the primary scores. Do not claim a factual hallucination rate
without an actual attributed review.

A behavioral improvement claim requires fewer failures to abstain on the normal-
target subset than the original adapter (invalid outputs and uncertain=false
abstentions are not successful abstentions), no increase in valid false failure
claims on that subset, at least 12/18 genuine failures correctly classified with
no decrease versus the original adapter, at least 12/18 correct uncertain
abstentions, and no increase in invalid outputs on the same test views. Report every tradeoff even
when this criterion fails. This is not production acceptance or a speed study.
Incidental inference/training timing is diagnostic telemetry on a shared GPU,
not a controlled cold/warm benchmark. No deployment, fault injection, quantization,
combined context-selection experiment, or replacement of the original artifacts.

## Execution integrity and failures

Bind every source module, relevant tests, this protocol, dependencies, model
config, complete dataset inventory, and prior token audit before CUDA/model load.
Capture those bytes in the run. The training worker checks regenerated token IDs
and targets before the first update, saves each verified adapter before validation,
and preserves completed outputs on failure. Use the workbench GPU mutex to avoid
simultaneous web inference. No automatic retry, overwrite, or resume; a failed
scientific execution remains a failed run with diagnostics.
