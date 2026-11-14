# Phase 2 memory choice: BF16 LoRA

Completed 2026-11-14 under the [fixed memory protocol](PHASE2_MEMORY_PROTOCOL.md).
**Choose BF16 LoRA for the next training experiment.** Three disposable optimizer
steps completed on the longest complete frozen train sequence, without OOM,
nonfinite gradients or nonfinite parameter updates. Peak allocated CUDA memory
was **4.850 GiB**, peak reserved **5.113 GiB**. QLoRA was not needed or tested.
This establishes feasibility for the measured configuration, not adaptation
quality, every possible sequence or an 8192-token training capacity.

## Configuration and data boundary

- NVIDIA GeForce RTX 5060 Laptop GPU, 8151 MiB reported device memory, Windows
  driver 621.14 through WSL2. Python 3.12.13, Torch 2.7.1+cu128/CUDA 12.8,
  Transformers 4.57.6, PEFT 0.17.1, Accelerate 1.15.0, four Torch CPU threads.
- Cached Qwen/Qwen3-1.7B, model/tokenizer commit
  `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`, BF16 CUDA/SDPA. Full original JSON
  prompt unchanged; no context reduction or base-model quantization.
- Rank 8, alpha 16, dropout 0.05, q/k/v/o and gate/up/down projections, no bias.
  **8,716,288 FP32 adapter parameters** train out of 1,729,291,264 total parameters
  including adapters. All trainable parameter names are recorded; base weights,
  embeddings and output head remain frozen and outside the optimizer.
- AdamW, FP32 adapter states, learning rate 2e-4, weight decay 0,
  gradient clipping 1.0. Batch 1, accumulation 4, effective batch 4, seed 42,
  non-reentrant gradient checkpointing and disabled cache.
- Integrity-verified frozen v1. Only the 50 train rows enter target construction,
  token counting, example selection or gradients. No validation or test inference,
  checkpoint selection, response repair or full-dataset training occurred.

Supervised strict-JSON targets copy the train gold category/root cause, deduplicate
gold evidence IDs, quote evidence excerpts in the explanation and use expected
read-only checks; ambiguous targets set uncertain=true. Gold does not enter the
system/user prompt. Answer plus EOS receives next-token cross entropy; prompt
tokens receive no loss. Projecting only the answer prediction positions avoids
materializing ignored prompt logits. A small actual Qwen3 test confirmed loss
and parameter-gradient equivalence with full-logit, prompt-masked training.

The longest total sequence is `case-cf3ba2e3cf18c8be01063850`, scenario `probe-02`:
**3,953 prompt + 409 completion/EOS = 4,362 tokens**. No truncation, packing or
padding was used. This same row was repeated for all 12 microbatches; optimizer
state was retained between steps. The configured 8192-token ceiling rejects
overlength examples; it is not the measured sequence length.

## Measurements

All memory below uses GiB (2^30 bytes). CUDA peaks reset before each optimizer
step and cover all four forward/backward passes, gradient clipping and AdamW.
The separate load peak includes BF16 model loading and adapter/input setup.

| Stage | Mean microbatch loss | Gradient norm before clipping | Seconds | CUDA allocated peak | CUDA reserved peak | CUDA free after step | Sampled RSS peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Load/setup | — | — | — | 3.238 | 3.246 | — | — |
| Step 1 | 1.7049 | 5.4074 | 37.26 | 4.786 | 5.111 | 0.955 | 2.032 |
| Step 2 | 1.3670 | 4.8127 | 20.61 | 4.850 | 5.113 | 0.953 | 2.032 |
| Step 3 | 0.9418 | 2.4094 | 20.56 | 4.850 | 5.113 | 0.953 | 2.032 |

Adapter squared L2 change was **1.619682**, positive and finite. Parameters and
gradients passed finite checks. Falling loss on one repeated supervised row
demonstrates a working update path; it does not demonstrate generalization.
No trained adapter was saved, selected or exposed through the UI.

Initial CUDA free memory was 6.868 GiB. The preregistered estimate subtracts
maximum PyTorch reserved memory, yielding **1.755 GiB** headroom, above the
**512 MiB** decision threshold. Actual free memory sampled after steps was about
0.953 GiB. External desktop/driver use changed relative to the initial snapshot;
the estimate assumes it stays fixed and is not a device-wide measured peak.
Allocated memory measures live PyTorch tensors; reserved memory includes its
allocator cache. Process-lifetime CPU RSS peak was 4.043 GiB; per-step sampled
RSS was 2.032 GiB. Neither is a total system memory measurement.

Timing is a single feasibility run, with first-step/kernel/optimizer warmup and
repeated data. It excludes token audit/model load and is not an inference benchmark
or a promised full-training duration. No throughput or quality comparison with
QLoRA follows from this run.

## Integrity and reproduction

The [109-file raw archive](reports/phase2-lora-memory-v1/) contains all losses,
memory measurements, token counts, selected target/token IDs, trainable names,
pre-load source/protocol/dependency/input pins, actual runtime versions and
post-run hardware query. The SHA256 of its `SHA256SUMS` is:

`d9184925763dd306bb6668398abc62ef9089232a86b00c1d95d60990f8917292`

Copy its captured `reproduction/` bundle to a writable location, cache the pinned
weights if absent and run `make training-memory-pilot` with a fresh output path.
Do not execute inside the archive. A writable captured-source CPU reproduction
verified source/dependency/protocol/input hashes, the complete frozen release,
all 50 targets/token counts and the longest example's exact token IDs. All three
captured pilot tests passed. This check does not rerun GPU training or guarantee
bitwise identical updates. Model weights are omitted from the archive.

Workspace validation: **294 tests passed**, Ruff lint/format, whitespace checks
and wheel/source-distribution builds passed. All prior published archive
inventories and seven Phase 0 source pins remain intact. Current Phase 2 source
and dependencies differ from the Phase 1 lock; use that experiment's captured
bundle to reproduce it.

## Next step and limits

The memory-choice roadmap item is complete. Full training remains pending:

1. Audit all train JSON targets for factual support, read-only checks and output
   length. Prompt lengths range 362–3984 tokens, completions 131–514 including
   EOS. One target exceeds the existing 512-token generation budget:
   `case-a1b16cfc76e03b263e8e34e3`, scenario `schedule-02`, 514 completion tokens.
   Resolve target concision or preregister a changed decoding cap before training;
   never silently truncate supervision or change the cap after seeing test scores.
2. Lock epochs, checkpoint/evaluation schedule, validation selection/tie rules,
   adapter inference settings, matched base control, final confirmation and factual
   review before full training. Preserve full original inputs so adaptation's
   effect is measured separately from context selection and quantization.
3. Train only on train scenarios, select only on validation and run one locked
   final confirmation. Prior test visibility and correlations between synthetic
   variants must remain explicit.

The longest total sequence need not maximize every memory component: answer-logit
memory also depends on completion length. The maximum-completion row has a shorter
1793-token total sequence and was not run through the GPU here. Future training
must record actual per-step peaks and preserve any OOM/failure instead of dropping
examples. No quality claim or completed full-training step follows from this pilot.
