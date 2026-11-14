# Phase 2 BF16 LoRA training protocol v1

Locked before full-training implementation or gradients, 2026-11-14. The scientific
plan is `configs/phase2-lora-v1.json`. A separate execution-source lock is required
after the runner is implemented/tested and before full training; do not describe
this plan as a hash lock of code that has not yet been written.

## Question and fixed controls

Does supervised BF16 LoRA improve diagnosis over the same unadapted Qwen3-1.7B on
the fixed frozen synthetic data? Isolate adaptation: retain full original JSON
inputs, the original `zero-shot-v1` system instruction and strict Prediction schema.
Do not combine context-v2 filtering, grouped formatting or quantization here.

Use frozen v1 manifest SHA256
`c60c7ebcdbcee390c571627dc1e2b444eb380e6197f64304eb42bc3d17b04d87`,
50 records / 14 disjoint scenarios in each split. Train gradients use train only;
validation alone selects an epoch. Existing Phase 0/1 reports, reviews and UI have
already exposed test. Final confirmation on that same test is not a new blinded
holdout; do not claim independent production generalization or restore blindness.

The base model/tokenizer revision is
`Qwen/Qwen3-1.7B@70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`, with the unchanged
model config pin `63f3140f1dfdff742c21abd2baa2b304d3dc9259140953372284a9c63dd50040`.
BF16 CUDA, SDPA, four Torch CPU threads, seed 42. Pin current `pyproject.toml`
and `uv.lock`: Torch 2.7.1+cu128, Transformers 4.57.6, PEFT 0.17.1. Record actual
runtime packages, hardware/driver, free VRAM, source and configuration checksums.
No runtime upgrades or changed kernels midway through the experiment.

## Supervision

Use only approved `gold-excerpts-v2` train targets from the
[complete audit](PHASE2_TARGET_REPORT.md), whose archive inventory pin is
`2551efc76634e378864e21720faab9cd64e8adafc01c585e4e26a714899d3ef7`.
Regenerated target text/token IDs must match all archived records before gradients.
Gold enters the supervised answer only; system/user builders receive PromptInput.
Do not generate gold validation/test answers for training or teacher forcing.

Train completions include native EOS, maximum 484 tokens in the audited release.
Use the inference chat prefix with thinking disabled and its empty thinking
preamble. Append the audited answer token IDs plus EOS without extra special
tokens. The entire prompt remains visible. Reject a completion above **512** or a
full train sequence above **8192**; no truncation, dropped rows, padding or packing.
The measured maximum train sequence is 4327, not a demonstrated 8192-token capacity.

Compute shifted mean cross entropy over answer plus EOS only, using Qwen's
`logits_to_keep` for positions `prompt_tokens - 1` through `sequence_tokens - 2`.
This is equivalent to full-logit training with prompt labels masked to -100;
preserve the tested loss and gradient equivalence. Average the per-example losses
over each accumulation group. Do not weight longer explanations more heavily by
silently changing to an across-example token-weighted objective.

## One fixed training run

- BF16 base frozen; only FP32 LoRA adapters train. Rank 8, alpha 16, dropout 0.05,
  bias none, target q/k/v/o and gate/up/down projections. No embedding/output-head
  training, full-model updates, CPU offload or quantization.
- Non-reentrant gradient checkpointing, `use_cache=false`, physical batch 1,
  gradient accumulation 4, effective batch 4 except the final group of each epoch.
- **Three full epochs** over all 50 train rows. Recreate original file order each
  epoch, then shuffle with Python `random.Random(42 + zero_based_epoch)`.
  Process the final two-row group and divide its losses by 2, not 4. This gives
  **13 optimizer steps per epoch, 39 total**, with 150 row visits.
- AdamW, learning rate **2e-4**, betas (0.9, 0.999), epsilon 1e-8, weight decay 0,
  `foreach=false`, gradient clipping global norm 1.0. Constant learning rate;
  no scheduler, warmup schedule, AMP scaler, early stopping or hyperparameter search.
- Assert only adapter parameters require gradients and enter the optimizer.
  Retain optimizer state across all epochs. Check finite loss, gradients and
  parameter updates; record exact row order, loss per microbatch/group, gradient
  norms, elapsed time and peak allocated/reserved CUDA and sampled RSS per step.
- Save an adapter-only safetensors checkpoint after **each epoch 1, 2, 3**, with
  base revision, target/prompt/data/source hashes, epoch/step and artifact inventory.
  Do not merge into or overwrite the cached base weights. Keep every candidate.
  Optimizer state is not saved; this first run does not support resume.

Start from a fresh base and fresh adapter initialization, never the disposable
memory-pilot weights. Any OOM/nonfinite/serialization failure fails the run and
retains its partial artifacts. Do not skip examples, retry failed steps in place,
silently change settings or select a partial run. A correction requires a new
versioned run and a disclosed reason; it is not a successful completion of v1.

## Validation and deterministic selection

Generate greedy predictions on **all 50 validation cases** for each epoch adapter,
with a separately freshly measured unadapted full-input control in the identical
dependency/runtime environment (200 validation predictions total). No teacher
forcing, validation gradients, prompt repairs or truncation. Use the original
inference limits: input maximum 16384, output maximum **512**, thinking disabled,
no sampling and no temperature/top-p/top-k sampling overrides. Save raw response,
strict parsing/reference failures, predictions, full-denominator metrics and
input/output token counts/latency/memory telemetry for every case and arm.

Select only among epoch checkpoints 1, 2 and 3, in this fixed order of criteria:

1. Greatest validation correct-category count over all **50** cases.
2. If tied, greatest fully valid output count (JSON, schema and references).
3. If still tied, **earliest epoch**.

Invalid/missing/inference-failed outputs count incorrect; do not shrink N. Use the
existing evaluator and six-class macro-F1 policy. Do not select by test, prose
quality, training loss, selected examples or retrospectively preferred metrics.
All three epoch results must exist, even if an earlier one looks better. The base
is a comparator, not a fourth adapter checkpoint; report if all adapters underperform
it. No additional epochs, learning-rate changes or second seed after validation.

Before any new test inference, save an immutable final lock of the selected
adapter's complete checkpoint inventory, epoch, all validation metrics/selection
decision, source/dependency/model/prompt/target/data hashes, this protocol, review
policy, benchmark IDs/repetitions and actual inference settings. The implemented
final runner must reject a mismatching adapter or source before loading weights.

## Final confirmation, review and benchmarks

Run one fresh unadapted control and the single selected adapter on all **50 test
cases** each, under the unchanged prompt/schema/512-token decoding budget. Test
is confirmation only; no test-based checkpoint changes, retries to improve outputs,
repair prompts, target rewrites or re-training. Save original raw responses even
when invalid; report inference errors and missing outputs separately while keeping
all cases in the primary denominator. Adapter inference uses `eval`, no gradients,
BF16 base plus its FP32 unmerged adapter, cache enabled; record the PEFT overhead.

Report correct/N accuracy, answerable accuracy, six-class macro-F1/per-class
support/confusion matrix, JSON/schema/reference validity, abstention supports and
behavior by ambiguity group, automatic flags and paired correctness. Preserve
all held-out scenario IDs and show per-scenario correct/total alongside per-class
results. Correlated variants are not independent observations; do not infer a
production guarantee or an unqualified significance claim from per-record counts.

Apply the unchanged [review protocol](REVIEW_PROTOCOL.md) to both final arms: up
to 14 outcome-stratified outputs per arm including invalid/abstained/ambiguous
cases. Review every sampled raw answer against its actual supplied context.
Report numerator/denominator of unsupported factual claims, support ratings,
recommendation relevance/safety and reviewer identity. Prefer two reviewers when
available, but a single-agent review is sufficient with its limitation explicit.
Keep reviewed rates null until complete; no review-based test retuning.

For both arms, reuse the exact **eight benchmark IDs and train warmup ID** fixed
in the published Phase 1 final archive, copied into the machine-readable plan.
This subset was fixed before Phase 2; do not select new cases based on its results.
Run **three cold and three warm repetitions per case per arm**: 24 measurements
per arm/mode, 96 total, separate from the 100 final quality predictions. Balance
arm order by alternating per case/repetition. Each cold sample starts a fresh
process and times imports/model/tokenizer/adapter load plus prediction from worker
entry; exclude interpreter startup and downloads, disclose OS cache not flushed.
Cold CUDA peaks include loading; CPU RSS is process lifetime. Warm mode loads each
arm separately once, discards one fixed train warmup and resets CUDA peaks per
prediction with sampled RSS. Quality runs also discard one train warmup per arm.
Record warmups separately; their labels/outputs do not select the adapter.

Show median/p95 latency, input/output tokens, allocated/reserved VRAM and RSS;
separate the longest-context case and disclose allocator/OS-cache/external-GPU
effects. No overall speed or memory claim follows from inference VRAM estimates
or the train pilot alone. Shared PEFT dependencies apply to the new base control
too; historical Phase 0/1 numbers remain separate context, not matched controls.

## Execution and completion gates

The next step implements the runner against this scientific plan. Test target
identity, prompt masking/loss, tail accumulation, frozen-base/adapter updates,
checkpoint persistence/reload, deterministic selection, split isolation and
source/checkpoint tamper rejection before a full run. Lock **all actual execution
sources** and dependencies before gradients, then lock the selected adapter before
test.

Use fresh output paths, atomic progress writes and preserve failures. Never write
inside data or published reports. After evaluation, archive raw train/validation/
test artifacts, exact adapters or their retained immutable locations/checksums,
selected-checkpoint manifest, settings, hardware and captured reproduction inputs.
Publish an externally pinned SHA256SUMS and verify prior archives unchanged.
Close training/metrics/scenario assessment roadmap items only after these results
exist. Neither the approved targets nor this locked plan completes Phase 2.
