# Abstention LoRA v2 results

The fresh v2 adapter met all predeclared behavioral improvement criteria on the new synthetic test. It reduced normal-target failure claims while retaining more genuine failures. This is a small, shared-family synthetic experiment, not production acceptance.

## Matched raw-model test

All arms used the same original zero-shot prompt, full inputs, greedy 512-token generation, and pinned base. No structured decoding, response repair, or application override contributed to these scores. Invalid outputs remain incorrect in every denominator.

| Arm | Category correct / 36 | Failure correct / 18 | Correct uncertain abstentions / 18 | Valid / 36 | Normal-target failure claims / 12 | Normal-target invalid / 12 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| base | 14 | 14 | 0 | 33 | 9 | 3 |
| old-lora | 18 | 14 | 4 | 30 | 6 | 2 |
| new-lora | 35 | 17 | 18 | 35 | 0 | 0 |

The normal-target subset covers running services, completed Jobs, recovered attempts, and unrelated-container failures. Missing diagnostics and unspecified targets are separate abstention cases. V2 correctly abstained on all 12 normal-target views, versus 4/12 for the original adapter.

The one invalid v2 result copied the incident ID incorrectly on a scheduling case. All 36 v2 responses passed JSON and schema parsing; the reference error still makes that case incorrect. It was not repaired or rerun.

## Scenario-level check

Each split contains 36 related views of 12 authored scenarios. Do not treat them as 36 independent operational incidents. The baseline-only subset is one view per scenario:

| Arm | Correct / 12 | Failure correct / 6 | Correct uncertain abstentions / 6 | Normal-target abstentions / 4 |
| --- | ---: | ---: | ---: | ---: |
| base | 5 | 5 | 0 | 0 |
| old-lora | 7 | 5 | 2 | 2 |
| new-lora | 12 | 6 | 6 | 4 |

## Training and selection

Fresh base initialization, original BF16/FP32 unmerged rank-8 LoRA settings, three epochs, 39 updates and 150 train visits. Only the 8,716,288 adapter parameters trained. The base and original adapter stayed unchanged. Training uses 40% abstention examples and shorter bounded-root-v3 targets; both dataset composition and supervision format changed. The original adapter was selected at epoch 2; v2 at epoch 3, so selected update counts also differ. Gains cannot be attributed to healthy examples alone.

| New checkpoint | Failure correct / 18 | Correct uncertain abstentions / 18 | Valid / 36 |
| --- | ---: | ---: | ---: |
| epoch 1 | 0 | 15 | 33 |
| epoch 2 | 17 | 16 | 36 |
| epoch 3 | 17 | 18 | 36 |

Epoch 3 was selected by the predeclared balanced tuple before test inference. Original/base validation controls scored 15/18 and 14/18 failures respectively, with 4/18 and 0/18 correct abstentions. Test ran once per arm in fresh processes after selection/tensor hashing. All 288 planned validation/test responses completed without inference errors; there was no early stopping, retry, resume, or hyperparameter search.

Peak allocated training memory was 3.929 GiB. Timing/memory are incidental diagnostics on a shared laptop GPU, not a controlled speed or memory comparison.

## Supplementary factual review

Codex reviewed all 12 baseline test outputs per arm using the support/claim/recommendation rubric. This is a post-selection supplementary sample, selected by baseline view rather than outcome, not the historical preregistered 14-case stratified sampler. It is same-agent review, not independent human review or an unbiased population rate.

| Arm | Outputs with unsupported factual claims / 12 | Safe recommendations / 12 | Unsafe | Ambiguous safety |
| --- | ---: | ---: | ---: | ---: |
| base | 9 | 10 | 1 | 1 |
| old-lora | 7 | 12 | 0 | 0 |
| new-lora | 2 | 12 | 0 | 0 |

Two v2 abstentions still contain unsupported absence claims: the completed-Job answer denies time-aligned diagnostics that are supplied, and the recovered-attempt answer makes an unqualified denial of a restart despite restart_count=1 and prior termination. Correct category/abstention does not validate the whole explanation. The separate application check remains a minimum category screen, not a full factual verifier. See the attributed [baseline review](reports/abstention-lora-v2/manual-baseline-review.json).

## Integrity and reproduction

Execution-lock SHA256: `58973a0411b0ce5ca2167a5ea5133e9adf3e66d7a44ec0ac018b1b49bc5277c6`.
Selection SHA256: `246ce069c02031ac0f10dccc13a7be05937354ad869df9f67996cc51b3ad0e4e`.
Selected checkpoint inventory: `df5d5ab48bca85d4f41bf17890154baefce9abb971057369ecebcd59328201d2`.
Selected tensor SHA256: `e6654f577dc7568450beff73b4d537306ff718cf0ad398fdd3324481255e53a1` (34,916,720 bytes; retained locally, excluded from Git).

Protocol/source commit: `52850db`; execution-lock commit: `5c0274a`; selected-adapter pin commit: `a9e642d`. The immutable [182-entry evidence archive](reports/abstention-lora-v2/README.md) retains raw records, all telemetry, checkpoints metadata, attributed review, locked sources/data/dependencies, and CPU analysis. SHA256 of its SHA256SUMS:

`ba5197300d9c6825a602557143d060914d97472b29a6ca99a55194f4b5c889a8`

A writable captured-source reconstruction restored the retained tensors, relocated only the request workspace path, verified the selected checkpoint, and reproduced [final analysis](ABSTENTION_V2_ANALYSIS.json) byte-for-byte without model inference. The sealed archive remained unchanged. Follow its README; a clone alone lacks adapter tensors. Later serving changes intentionally differ from the locked research source; use the captured source instead of rewriting historical locks.

Before gradients, 356 tests and lint/format passed; the focused v2 tests were rerun after final policy/counter changes. Original frozen v1 and all prior sealed experiment archives remain unchanged.

## Limits and next work

Test identities/views are held out, but families and synthetic templates are shared across splits. Codex inspected gold during data authoring and review; this test is not blinded or independent production evidence. The application still needs broader independently collected scenarios and independent factual review. No quantization, context-selection combination, fault injection, production rollout, or controlled latency benchmark was performed. The original Phase 2 50-case results remain separate historical results; do not compare their percentages directly with this 36-view dataset.

## Post-experiment interactive replay

After sealing scientific evidence, the selected tensor was mirrored to the local
workbench as a separately identified v2 backend. On the exact saved staging
snapshot previously misdiagnosed as a crash, v2 structured mode returned
insufficient_evidence and uncertain=true, citing running status and startup logs.
The input bytes match the original run. There were no parse/schema/reference
errors; the application assessment is abstained, not an override of a failure.
This is one unscored snapshot replay, not an additional scientific test result.
The generated root cause reached its 240-character serving bound and ends with a
fragment; the UI exposes that limitation instead of rewriting the model record.
Local replay job: `d98125af-700a-4c5f-aea5-e63940b8c947`.

Serving integration verification: all 359 tests, full browser acceptance, pinned
adapter integrity checks, lint/format, and wheel/sdist builds passed. The original
snapshot and replay inputs are byte-identical; frozen v1 and the sealed study
inventory still verify after integration. No study was rerun or lock rewritten.
