# Phase 2 LoRA training and validation

Completed 2026-11-14. The fixed three-epoch run completed **39 optimizer updates**
and **150 train-example visits**. The preregistered rule selected **epoch 2**, with
**41/50 correct validation diagnoses (82%)**, versus **17/50 (34%)** for the fresh
unadapted control. Valid outputs increased from **36/50 to 47/50**.

These are validation results used for checkpoint selection, not final test results.
No new test inference, factual review of predictions or repeated inference benchmark
was performed. Phase 2 remains in progress until those separate steps are complete.
Prior Phase 0/1 reports, reviews and UI already exposed test; later confirmation
must continue to disclose that visibility.

## Fixed experiment

The run followed [PHASE2_TRAINING_PROTOCOL.md](PHASE2_TRAINING_PROTOCOL.md), the
[scientific plan](configs/phase2-lora-v1.json) and the verified
[execution-source lock](configs/phase2-lora-execution-v1.json). All 52 pinned files
and installed runtime versions remained unchanged through execution.

- Qwen/Qwen3-1.7B model/tokenizer revision
  `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`; BF16 CUDA/SDPA base, four Torch
  CPU threads. Torch 2.7.1+cu128, Transformers 4.57.6, PEFT 0.17.1.
- Frozen v1: 50 train cases / 14 scenarios; validation has 50 cases / 14 different
  scenarios. Only train received gradients. Approved `gold-excerpts-v2` targets,
  unchanged full original-JSON input/system prompt, no context filtering or quantization.
- FP32 LoRA only, **8,716,288 trainable parameters**; rank 8, alpha 16, dropout
  0.05, q/k/v/o and gate/up/down projections, no bias or base-weight updates.
- AdamW learning rate 2e-4, betas (0.9, 0.999), epsilon 1e-8, weight decay 0,
  clipping 1.0, no scheduler. Batch 1 / accumulation 4, final two-row group divided
  by 2, deterministic seed-42-plus-epoch shuffle, three full epochs, no resume.
- Non-reentrant gradient checkpointing, answer-plus-EOS-only next-token loss,
  sequence rejection ceiling 8192, actual maximum 4327. No truncation or packing.
- Greedy validation, thinking disabled, unchanged 512-token output cap. One fresh
  base control plus all three adapters: **200 predictions**, plus four separately
  saved discarded train warmups. All inference-error counts were **zero**.

## All validation results

| Configuration | Correct / 50 | Accuracy | Six-class macro-F1 | Valid / 50 | Outputs reaching 512 tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fresh unadapted base | 17 | 34% | 0.3656 | 36 | 0 |
| Epoch 1 | 17 | 34% | 0.4263 | 25 | 19 |
| **Epoch 2 — selected** | **41** | **82%** | **0.8484** | **47** | **2** |
| Epoch 3 | 40 | 80% | 0.8359 | 47 | 2 |

All invalid/missing outputs stay incorrect in denominator 50. The base had 13
JSON-parse failures and one reference failure. Epoch 1 had 23 parse and two schema
failures; epochs 2 and 3 each had three parse failures. Output-limit hits were
retained as generated; they do not imply that every such response was invalid.
No repairs, substitutions, changed limits or extra training runs improved scores.
All **50/50 base raw responses exactly match** the prior Phase 1 full-input
validation reference; the new runtime envelopes and timings remain separate.

Epoch 2 won on the primary greatest-correct-count criterion; no tie-break was
needed. All three adapters were considered, and the base remained a comparator.
Paired base/selected correctness: **13 both correct, 4 base-only, 28 adapter-only,
5 neither**. The improvement is not uniform across scenarios:

| Validation scenario | Base correct / N | Selected correct / N |
| --- | ---: | ---: |
| config-03 | 0/4 | 4/4 |
| config-04 | 0/4 | 3/4 |
| crash-03 | 1/4 | 4/4 |
| crash-04 | 3/4 | 0/4 |
| image-03 | 3/4 | 4/4 |
| image-04 | 1/4 | 4/4 |
| oom-03 | 1/4 | 4/4 |
| oom-04 | 1/4 | 3/4 |
| probe-03 | 0/4 | 4/4 |
| probe-04 | 0/4 | 3/4 |
| schedule-03 | 4/4 | 3/4 |
| schedule-04 | 3/4 | 4/4 |
| unknown-03 | 0/1 | 0/1 |
| unknown-04 | 0/1 | 1/1 |

Selected answerable accuracy is **40/48**. It correctly abstained on **1/2**
missing-diagnostics cases; validation has **zero target-ambiguity support**.
The crash-04 regression remains visible despite the aggregate gain. These are
correlated synthetic variants; the per-record counts do not establish independent
production performance or a statistical generalization guarantee.

Automatic factual flags were zero for all four arms, but reviewed hallucination
rates remain **null**. Review samples are archived unfilled. Classification and
schema improvements do not establish factual reliability, recommendation safety
or a zero hallucination rate; those require the separate preregistered review.

## Training trace and memory

| Epoch | Train visits | Updates | Online mean microbatch loss | Sum of measured optimizer-step seconds |
| --- | ---: | ---: | ---: | ---: |
| 1 | 50 | 13 | 1.2170 | 298.46 |
| 2 | 50 | 13 | 0.5563 | 126.64 |
| 3 | 50 | 13 | 0.1931 | 117.95 |

Every seeded row order and two-row tail was verified. Losses/gradients/parameters
passed finite checks. Final epoch-3 adapter squared L2 change from initialization
was **57.980143**. These online losses measure predictions while weights change;
they are not fixed-checkpoint train evaluation or proof of generalization.

Hardware: RTX 5060 Laptop GPU, 8151 MiB reported memory, driver 621.14 through
WSL2, CUDA runtime 12.8. Training-step peak allocated CUDA memory was **4.836 GiB**,
reserved **6.295 GiB**, sampled CPU RSS **2.163 GiB**. Training-worker lifetime CPU
RSS peak was **4.050 GiB** across loading/training/validation. Allocated tensors,
allocator reservations, process RSS and whole-device memory are different scopes.
The varying sequence shapes and retained allocator cache make reservations larger
than in the single-example pilot. This completed run demonstrates feasibility in
its observed environment, not guaranteed headroom on every device/session.

The 543.05 summed optimizer-step seconds exclude model loading, checkpoint writes
and validation. Quality-prediction means were 20.02 seconds for base and 21.11 for
epoch 2, but adapter validation retained the optimizer and allocator state while
the base was fresh. Output lengths and host/GPU conditions also differed. These
measurements are not the planned repeated, isolated inference speed comparison.

## Checkpoints, archive and reproduction

Selected local adapter:
`experiments/runs/phase2-lora-v1/checkpoints/epoch-2/adapter_model.safetensors`.
Its tensor SHA256 is:

`983d82627e6170508f48430508e6cce5534a8d18452aea4075c90f16195fe125`

Its full checkpoint inventory SHA256 is:

`5117cfb6892993c45e5a48da7b253b6cd8588b0c9dd6454e67cafa51b50f0a49`

All three adapters remain at their versioned original local checkpoint paths.
Each safetensors file is 34,916,720 bytes. **Tensor files are not bundled in Git**;
their paths, byte counts and hashes are published in
[checkpoint-tensor-retention.json](reports/phase2-lora-v1-validation/checkpoint-tensor-retention.json).
A clone alone does not contain those tensors; verification/inference requires
the retained files or exact copies. The base weights are also omitted.

The [431-entry results archive](reports/phase2-lora-v1-validation/) retains raw
train/validation logs, every response/error, all metrics and unfilled review
samples, complete configuration/checkpoint manifests, selected-epoch decision,
hardware, original inputs and captured reproduction sources/dependencies/data.
Checkpoint indexes still list their externally retained tensor files; the top-level
index covers exactly the bundled archive files. Its `SHA256SUMS` SHA256 is:

`5c5c38eef0db684dec28bef2d37ef57a63183a2c721fcd4d2e0d7e83b1a7f3ff`

A writable captured-source CPU reproduction, using the retained local tensors,
verified all three checkpoint inventories/finite values/8,716,288 parameters,
recomputed validation metrics and reproduced the exact epoch-2 selection. It did
not run inference or training. Follow the archive README to restore tensors and
adjust only the copied checkout path before re-evaluation; never execute inside
the published archive. The unchanged execution sources had passed 305 pre-run
tests plus the earlier 14-test captured preparation check. No code/dependencies
were changed during training. Prior published archives and data remain unchanged.

Next: implement and lock selected-adapter final confirmation/review/benchmarks
before new test inference. Final assessment on distinct test scenarios remains
open; this validation-selected checkpoint is not a completed Phase 2 result.
