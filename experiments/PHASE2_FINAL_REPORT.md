# Phase 2 final report: LoRA improves labels, with unresolved reliability and cost

Completed 2026-11-15. **Phase 2 is complete under the documented pre-test execution amendment.** The validation-selected epoch-2 adapter achieved **41/50 correct diagnoses (82%)**, versus **25/50 (50%)** for the fresh full-input base: 16 additional correct cases, or 32 percentage points. Six-class macro-F1 rose **0.4821 → 0.8839**.

Other outcomes limit that gain: valid outputs fell **45/50 → 44/50**, neither arm correctly abstained on the two ambiguity cases, and the single-agent stratified factual review flagged **8/14 outputs in each arm**. The unmerged adapter also measured slower and used slightly more peak allocated GPU memory. This establishes a label-accuracy gain on this previously visible synthetic test, not broadly reliable production diagnosis.

## Locked comparison and test visibility

The [scientific protocol](PHASE2_TRAINING_PROTOCOL.md), [scientific plan](configs/phase2-lora-v1.json), [training/validation record](PHASE2_TRAINING_REPORT.md) and [final execution protocol](PHASE2_FINAL_EXECUTION.md) fix the experiment. Epoch 2 won on validation correct count before any new test inference. The [final lock](configs/phase2-final-v1.json) bound its complete checkpoint inventory, all validation metrics, source/dependency/data/prompt/model hashes and exact benchmark IDs/repetitions. No checkpoint change, re-training, test-based tuning, response repair or output substitution followed confirmation.

Both arms use the pinned Qwen3-1.7B revision, BF16 CUDA/SDPA base, four CPU threads, seed 42, identical full original JSON observations, unchanged system instructions and greedy 512-token generation with thinking disabled. LoRA uses the same FP32 unmerged rank-8 adapter selected from three epochs; no context filtering, merging or quantization. Final inference retained no optimizer/training graph.

**Prior visibility:** Phase 0/1 reports, reviews and the web UI had already exposed this frozen test. It is confirmation on that existing split, not a new blinded holdout. Train, validation and test scenarios are disjoint by ID, but variants share authored mechanisms and wording. Counts are correlated synthetic examples, not independent production incidents.

## Full-denominator final quality

| Arm | Correct / N | Accuracy | Six-class macro-F1 | Valid outputs | Correct ambiguity abstentions |
| --- | ---: | ---: | ---: | ---: | ---: |

| Base zero-shot-v1 | 25/50 | 50% | 0.4821 | 45/50 | 0/2 |
| Epoch-2 lora-v1 | 41/50 | 82% | 0.8839 | 44/50 | 0/2 |

Each arm generated once for all 50 test incidents / 14 scenarios. All 100 predictions and four discarded train warmups completed without inference errors. Every invalid output remains incorrect in N=50: base had five parse failures, adapter six; neither arm had a schema/reference failure after parsing. The adapter reached the 512-token cap on four outputs; the base on none. No invalid JSON was repaired.

Answerable accuracy: base **25/48**, adapter **41/48**. Neither correctly abstained on the one missing-diagnostics case or the one target-ambiguity case. The adapter explicitly misattributed a historical attempt-1 OOM to current attempt 3 in one case; in the other it acknowledged multiple targets in prose but still chose a cause with uncertain=false. Training and validation lacked target-ambiguity examples.

Paired correctness: **19 both correct, 6 base-only, 22 adapter-only, 3 neither**. All 50 base raw responses exactly match Phase 1’s original full-input final reference. Fresh envelopes, timings and the shared PEFT dependency environment are retained separately.

| Test scenario | Base correct / N | Adapter correct / N |
| --- | ---: | ---: |

| config-05 | 0/4 | 4/4 |

| config-06 | 0/4 | 4/4 |

| crash-05 | 4/4 | 1/4 |

| crash-06 | 4/4 | 4/4 |

| image-05 | 3/4 | 3/4 |

| image-06 | 0/4 | 4/4 |

| oom-05 | 0/4 | 4/4 |

| oom-06 | 4/4 | 4/4 |

| probe-05 | 2/4 | 4/4 |

| probe-06 | 0/4 | 4/4 |

| schedule-05 | 4/4 | 2/4 |

| schedule-06 | 4/4 | 3/4 |

| unknown-05 | 0/1 | 0/1 |

| unknown-06 | 0/1 | 0/1 |


The gain is not uniform: crash-05 regressed 4/4 → 1/4 and schedule-05 4/4 → 2/4. Historical rules remained 100% on this authored test in Phase 0; that strong synthetic-corpus result is context, not a newly repeated runtime comparator or a guarantee on independent cluster data.

## Factual review

Both unchanged outcome-stratified samples contain 14 outputs, including invalid and ambiguous cases. The base’s prior Phase 1 judgments were carried forward **only after exact equality of all 50 raw responses and every immutable field of all 14 review worksheets**. The source hash/provenance is archived; this is not an independent fresh review. The adapter received a fresh case-by-case Codex agent review on 2026-11-15.

| Arm | Unsupported factual claim | Support: supported / partial / unsupported | Relevant checks | Safe checks |
| --- | ---: | --- | ---: | ---: |
| Base | 8/14 | 4 / 8 / 2 | 12/14 | 14/14 |
| Adapter | 8/14 | 5 / 8 / 1 | 11/14 | 14/14 |

These equal unweighted sampled rates do **not** establish a factual-support improvement or a population hallucination estimate. It is one agent, not independent human review; samples intentionally emphasize invalid/abstained outcomes and correlated variants. Missing recommendations are marked unusable/relevance=false, while absence of an unsafe action is not itself unsafe. Rating notes retain judgment-sensitive scope distinctions.

Concrete adapter issues include a correct missing_config label paired with the false claim that renderer-settings is absent from demo-shared (the inventory says it exists there); pod names presented as container names; calling CrashLoopBackOff a restart policy; established-restart claims beyond supplied backoff/current-attempt facts; and quoting benign note contents under incorrect observation IDs. A correct citation ID alone does not prove support. The historical-attempt error is a separate severe temporal misattribution.

Conversely, the supported JVM OOM case includes allocation/cgroup measurements that establish limit exhaustion, not merely a configured limit. A truncated anti-affinity response contains supported factual prose but remains classification-invalid. Wrong taxonomy/certainty alone is not automatically an invented factual claim. All exact raw inputs, outputs and notes remain available for checking these judgments.

Automatic flags were zero in both full arms; their narrow checks missed these semantic problems. Original quality metrics retain a null reviewed rate. Only confirmation-reviewed.json joins validated completed reviews. The older Phase 0 reference 9/14 versus Phase 1 8/14 judgment difference remains documented in Phase 1 review-history.json; no reference-model improvement is inferred from that reviewer variation.

## Repeated inference cost

Fixed subset: the same eight preselected test inputs (seven category/hash choices plus the longest serialized original input), three repetitions per arm/mode: **24 cold and 24 warm observations per arm, 96 total**. All have zero inference errors. Every one of the 48 benchmark responses per arm exactly matches that case’s original confirmation response. Subset validity is 24/24 base and 18/24 adapter in each mode; it must not replace full-test validity.

| Arm / mode | Median seconds | p95 seconds | Peak RSS GiB | Peak allocated GPU GiB | Peak reserved GPU GiB |
| --- | ---: | ---: | ---: | ---: | ---: |

| zero-shot-v1 / cold | 18.75 | 21.12 | 4.035 | 3.829 | 3.961 |

| zero-shot-v1 / warm | 10.96 | 14.96 | 1.688 | 3.828 | 4.064 |

| lora-v1 / cold | 29.43 | 52.05 | 4.035 | 4.026 | 4.176 |

| lora-v1 / warm | 21.41 | 46.66 | 1.691 | 4.024 | 4.314 |


Cold timing starts before imports/checks/loading/prediction in a fresh process, excluding interpreter startup/downloads; OS caches were not flushed. Cold CUDA peaks include loading and CPU RSS is process lifetime. Warm timers exclude loading and one discarded train warmup per arm, reset CUDA peaks per prediction and sample RSS. Allocated tensors, reserved allocator memory and process RSS are different scopes. Hardware: RTX 5060 Laptop GPU, driver 621.14, 8151 MiB reported device memory, CUDA 12.8.

**Pre-test order amendment:** cold arm order alternated by case/repetition as planned. Warm arms ran in isolated base-then-adapter blocks because the single GPU cannot comfortably keep two independent models resident. This deviation from originally alternating warm pairs was documented and locked before new test outcomes. Time, temperature, host and cache effects remain confounds; no causal speedup claim is made. Even with these limits, the recorded unmerged configuration was slower in both measured modes, not a speed improvement.

Inputs are identical: subset median 1368.5 tokens, maximum 3903. Output medians were 254 base / 250 adapter, but adapter outputs extended to 512 versus base maximum 300. Output-length tails and unmerged FP32 adapter operations contribute possible runtime differences; this experiment does not isolate their causal shares.

The longest case (case-89acecb0a1bd852655e6ed6a) had cold medians **19.29 → 52.88 s** and warm **13.07 → 47.45 s**. The adapter repeated irrelevant/misattributed benign notes and reached the output cap; its three observations per mode were invalid, while the base’s were valid. This is a fixed-case stratum, not a general long-input performance estimate. Complete base-seven/longest-case strata are archived.

## Integrity, retention and reproduction

Final lock SHA256: `5a426b52d5c354af534689732990247191e54f771060d60a4e0c701cef69b76d`. Selected epoch-2 checkpoint inventory pin: `5117cfb6892993c45e5a48da7b253b6cd8588b0c9dd6454e67cafa51b50f0a49`. The exact adapter tensor remains retained locally at both original training/final run paths; its SHA256, byte count and restoration instructions are in adapter-tensor-retention.json. Tensors/base weights are not bundled in Git; a clone alone does not contain them.

The [948-entry final archive](reports/phase2-final-v1/) retains all raw quality/benchmark artifacts, original inputs, completed reviews and provenance, per-scenario/paired/stratified summaries, configurations, checkpoint metadata and captured reproduction sources/dependencies/data. SHA256 of its SHA256SUMS:

`9089bb68a07db41a441485737a51a8f7d833affb26fb22dfe85f7d58cba37ead`

A writable captured-source CPU reproduction restored the retained tensor and historical selected-checkpoint metadata, verified final/training/data/runtime pins and reproduced both arms’ quality metrics, review summaries and cold/warm aggregates without inference/training. See the archive README for reconstruction paths. Never execute/install in the published archive.

All 307 pre-inference tests, lint/format and builds passed; model/runtime sources stayed fixed through the measured run. Prior published archives remain unchanged. The 12-slide [presentation](../presentation/README.md) provides editable PowerPoint, a matching PDF, speaker notes, scientific chart assets and the exact evidence JSON.

## Phase 2 conclusion

LoRA improved primary category accuracy on this visible frozen test while preserving the experimental controls. It did not improve strict output validity, sampled factual-claim rate or measured inference speed. Both arms failed the ambiguity abstention check. Phase 2 is closed with those tradeoffs and protocol limitations explicit. Phase 3 quantization/combined-system experiments, broader independent scenarios and independent human review remain future work; they were not performed to improve this result.

Presentation delivery inventory (33 entries), SHA256 of presentation/SHA256SUMS:

`5d86cd375aa44ff732e9c0a02d5b1b06bd83b9472dacf6b52f71df4fdb15cb6d`

Presentation reframed 2026-11-16 around teaching small models when not to
diagnose. Its 12 slides introduce the unscored staging failure on slide 2, then
separate this original study from abstention-v2 in a four-act research narrative.
The final delivery qualifies factual reliability as observed in the small review,
foregrounds abstention with retained failure detection on slide 8, and moves the
original inference-cost benchmark to slide 11. It includes revised charts,
speaker notes, a timed demo/fallback guide,
and both evidence JSON files. Original measured results and sealed archives remain
unchanged; the delivery inventory covers the regenerated presentation artifacts.
