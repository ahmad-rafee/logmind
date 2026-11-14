# Phase 2 training-memory pilot v1

Specified before pilot execution, 2026-11-14. This is a train-only hardware and
training-path feasibility check, not an adaptation-quality experiment.

## Fixed scope

- Verify frozen v1 integrity against manifest pin
  `c60c7ebcdbcee390c571627dc1e2b444eb380e6197f64304eb42bc3d17b04d87`.
  Integrity verification reads release artifacts; only `train.jsonl` enters
  tokenization, target construction, example selection or gradient computation.
- Use the unchanged full original-JSON `zero-shot-v1` prompt, cached
  Qwen/Qwen3-1.7B revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`,
  tokenizer revision identical, BF16 CUDA/SDPA, seed 42, four Torch CPU threads.
  No context filtering or quantization. Prior test visibility from Phases 0/1
  remains disclosed; no test outputs enter this pilot.
- Pin Torch 2.7.1+cu128, Transformers 4.57.6 and PEFT 0.17.1; capture the
  complete locked dependency file, source and actual runtime package versions.
- LoRA rank 8, alpha 16, dropout 0.05, no bias, targeting q/k/v/o and
  gate/up/down projections. Only FP32 LoRA parameters train; base BF16 weights,
  embeddings and output head stay frozen. AdamW with FP32 adapter states,
  learning rate 2e-4, weight decay 0, gradient clipping norm 1.0.
- Batch size 1, accumulation 4 (effective batch 4), non-reentrant gradient
  checkpointing, cache disabled. No packing, padding, AMP scaler, CPU/model
  offload, scheduler or adapter checkpoint.

## Supervision and selection

Construct a strict `Prediction` JSON answer from each train incident: category
and root cause from gold, evidence IDs deduplicated in their original order,
explanation from root cause plus literal cited gold excerpts, recommended checks
from expected read-only actions, uncertain iff category is insufficient_evidence.
Gold is present only in the supervised answer, never in the user/system input.
These synthetic teacher targets do not establish answer quality; audit them
before a later full-training protocol is locked.

Render the identical inference chat template with `enable_thinking=false` and its
empty thinking preamble. Append separately encoded answer tokens and one native
EOS (`im_end`) token. Tokenize without added special tokens or truncation. Record
prompt, completion and total lengths for all 50 train rows; select maximum total
sequence length, breaking ties by lexically greatest incident ID. The ceiling is
8192 total tokens; any overlength row rejects the pilot rather than dropping facts.
The ceiling is a rejection bound, not a claim of testing an 8192-token sequence.

Use next-token mean cross entropy over answer plus EOS only. At position
`prompt_tokens - 1`, predict the first answer token, continuing through EOS.
Use the pinned Qwen implementation's `logits_to_keep` tensor to project only
those hidden positions. This is algebraically the same objective as shifting
full logits and masking all prompt labels with -100; the whole prompt still
participates in attention. It avoids allocating vocabulary logits for ignored
prompt positions. Test loss/gradient equivalence on a small actual Qwen3 model.

Repeat the **same longest complete train example** for three optimizer steps,
four accumulated microbatches per step, with optimizer state retained. Record
every loss, gradient norm, elapsed time, allocated/reserved CUDA peaks, sampled
RSS and final adapter parameter change. Require finite nonzero gradients,
finite updated parameters and a positive finite adapter delta. Loss reduction
on this repeated example is not evidence of generalization or convergence.
No validation inference, checkpoint selection or test confirmation occurs.

## Decision and provenance

First try BF16 LoRA. Choose it as feasible for the measured sequence/settings if
all three steps complete and estimated peak headroom is at least **512 MiB**.
Compute headroom conservatively as initial CUDA free memory minus maximum
reserved PyTorch memory across load and steps, holding initial external use
constant. Capture free memory after each step too. External desktop/GPU use may
change during the run; this estimate is not a device-wide peak or a guarantee.

If OOM occurs or headroom is below the threshold, retain failure artifacts and
specify a separate NF4 QLoRA pilot before choosing it. Do not silently shorten
input, skip a failed step, reduce adapter scope or claim QLoRA fits without a
measurement. Other runtime failures require diagnosis, not a quantization choice.

Use a new output directory; reject data/report/source output paths and reuse.
Snapshot source, protocol, model config, dependencies and train bytes before
model loading. Preserve partial progress and errors. Run as a fresh CLI process;
no pre-existing model state. Source/dependency changes in Phase 2 mean old Phase 1
locks must run from their captured writable reproduction bundles.

Record limitations and actual hardware, archive raw results with SHA256SUMS,
then mark only the memory-choice roadmap step complete. Next, audit train
targets and preregister epochs, validation/checkpoint selection, final confirmation,
factual review and matched inference benchmarks. Do not start a full training run
as part of this pilot. Keep all prior archives and dataset bytes unchanged.

Implementation references: [PEFT quicktour](https://huggingface.co/docs/peft/en/quicktour),
[LoRA configuration](https://huggingface.co/docs/peft/en/package_reference/lora),
[Transformers checkpointing API](https://huggingface.co/docs/transformers/v4.57.1/en/main_classes/model).
The pinned local Qwen3 forward implementation was inspected for `logits_to_keep`;
newer documentation does not change the installed runtime.
