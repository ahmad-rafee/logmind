# Phase 2 runner implementation and execution lock

Completed 2026-11-14. The train/validation runner is implemented and tested against
the unchanged [scientific protocol](PHASE2_TRAINING_PROTOCOL.md) and
[plan](configs/phase2-lora-v1.json). Its separate
[execution lock](configs/phase2-lora-execution-v1.json) pins **52 files** plus
installed Python/Torch/Transformers/PEFT/Accelerate/NumPy/Safetensors/psutil versions.
No full training run, experiment adapter or new dataset inference was produced.

Execution-lock SHA256:
`6ec7c03a74f334bff99310b6da9fe10a48a901c487b97a53bd81606e187b72e3`

## Runner behavior

`training_runner.py` verifies the published scientific-plan hash, approved target
archive, frozen data, every package Python source, preparation/protocol/dependency
files, Makefile, training tests/fixture and installed runtime before weights load.
An added, removed or changed Python source rejects the lock. It refuses existing
output paths and writes outside data/source/published archives only.

Preparation copies train/validation bytes, fixed train warmup and approved target
token IDs, then captures pinned sources/tests, the execution lock, dependencies,
frozen release and required historical review archives for reproduction. Workers
verify these inputs and the loaded checkout path before optional model imports;
exclusive stage markers reject repeated worker entry. There is no test mode.

The orchestrator first launches a fresh unadapted validation process. One separate
training process then retains the same optimizer across all three epochs. The
training worker regenerates all 50 approved target texts/token sequences before
creating adapters or gradients. It follows the fixed shuffle, accumulation and
actual-size tail denominator: 13 steps per epoch, 39 updates and 150 row visits.
Only FP32 LoRA parameters enter AdamW; base weights remain frozen. Finite loss,
gradients/updates and final positive adapter change are checked.

Each microbatch loss is saved before backward; completed steps record order,
gradient norm, elapsed time, sampled RSS and allocated/reserved CUDA peaks. Worker
environment files record actual GPU/driver/runtime, pre-load free memory and load
peaks. OOM, nonfinite values, worker or serialization failures retain partial
evidence and fail the run; no resuming, overwriting or dropping rows.

After each epoch the worker saves adapter-only safetensors plus config/manifest,
compares saved tensors with RAM and seals the checkpoint inventory. Validation
uses that verified in-memory adapter, with eval mode and restored Python/NumPy/
Torch RNG so validation does not change subsequent training dropout. The optimizer
remains retained during these validation predictions; their timing/memory is not
the final isolated inference benchmark.

The parent verifies all three checkpoint inventories/configurations, complete
training counts and prediction checkpoint/source identities, then recomputes
validation metrics from raw records. The existing locked selector chooses correct
count, valid-output count and earliest epoch, always with denominator 50. All
three adapters remain available. `selection.json` records the selected inventory,
all validation metrics, base control and scientific/execution hashes. Its status
explicitly requires a separate final-test execution/selected-adapter lock.

## Verification evidence and limits

**305 workspace tests passed**, plus Ruff lint/format, whitespace checks and wheel/
source builds. New checks cover:

- Actual small random Qwen3/PEFT CPU training: two-example tail scaling against
  an independent mean-loss update, frozen base weights and changed adapters.
- FP32 AdamW moments and step-state retention across validation.
- Python/NumPy/Torch RNG and training-mode restoration.
- Real adapter safetensors save/reload and matching model logits.
- Cached generation through the existing `LocalModel.predict` path with the tiny
  PEFT model. The tokenizer/output is a test stub; no quality score is inferred.
- Fake complete orchestration retaining all 200 validation cases, deterministic
  selection, source/input/checkpoint tamper rejection, split/test-mode guards,
  exclusive worker entry and retained failures with refused resume.

CPU preparation using the actual installed runtime passed. A writable copy of
its captured source/data/dependency snapshot verified all execution/scientific/
review pins, reproduced every approved target/token ID and passed all **14
training-specific tests**. The copied code's import path was verified. This did
not load the 1.7B model, run CUDA training or produce validation/test predictions.
The full CUDA worker and experiment outcomes remain to be exercised by the full
run; tiny-model and fake-backend tests are not evidence of generalization or a
successful 39-update GPU experiment.

[Readiness archive](reports/phase2-runner-v1/) holds the lock copy, preparation/
reproduction checks and test/build metadata. It is verification evidence, not a
standalone model/application bundle. SHA256 of its five-entry `SHA256SUMS`:

`b17c18d667d458ab06a49c178a2758b856f5a6cceea1cbdc8da573b31e02561c`

## Next execution step

```bash
make training-execution-verify
make training-run TRAINING_RUN_DIR=experiments/runs/my-phase2-lora-v1
```

The second command launches the full fixed training/validation experiment,
including 200 validation predictions plus four separately recorded train warmups.
Use cached pinned weights and a fresh output directory. After it succeeds,
implement/lock final selected-adapter confirmation and repeated benchmarks before
any new test inference. No test-based retuning is allowed. Prior test visibility
and correlated synthetic variants remain explicit throughout Phase 2.
