# LogMind — 12-slide speaker notes

Target length: approximately 10–12 minutes, plus questions.

## 1. LogMind: evidence-grounded Kubernetes diagnosis

Sources: experiments/PHASE2_FINAL_REPORT.md; experiments/reports/phase2-final-v1/. The project is motivated by ZadAlkhier operations, but the evaluation data are synthetic snapshots, not a production validation. The research question is whether a small local instruction model can produce useful, evidence-linked diagnoses, and how prompting, adaptation, factual reliability and inference cost interact. We will distinguish validation used for selection from final confirmation. The final test has prior visibility from earlier phases; it is not a newly blinded holdout. Suggested opening: start with the operational need, then make the measured scope explicit. Timing: 45 seconds.

## 2. Diagnose the supported cause from a supplied snapshot

Source: README.md, DATA_AND_EVALUATION.md and scenario templates. Kubernetes symptoms can have different underlying causes: exit 137 alone does not prove OOM, readiness failure is different from a liveness-triggered shutdown, and an old attempt must not explain the current failure. The system receives only supplied observations. It produces a structured diagnosis and read-only checks; it does not execute remediation. The main failure risks are unsupported deeper causes, mixed attempts and confident answers when evidence is incomplete. Motivation comes from operations, while the measured corpus remains deliberately synthetic. Timing: 45 seconds.

## 3. An explicit boundary between evidence and evaluation

Sources: CODE_FLOW.md; src/logmind/prompts.py, schemas.py and evaluation.py. Only PromptInput fields enter the prompt: incident ID and supplied observations. Gold category, root cause, scenario identity and expected actions remain outside model input. During supervised training, gold is the answer to learn, not part of the system/user prefix. Raw model text is retained and reparsed. JSON syntax, exact schema and evidence references are separate checks; invalid outputs count incorrect in the full denominator. Factual review then checks whether cited observations actually support the prose. Timing: 55 seconds.

## 4. 150 synthetic incidents; scenario-isolated splits

Sources: DATA_AND_EVALUATION.md and data/frozen/v1/manifest.json. There are 42 scenario templates and 150 seeded synthetic records. Each split contains 50 records and 14 distinct scenarios. The six answerable classes have related baseline, wording, noisy and long variants; ambiguity cases add missing-diagnostic and target-selection challenges where supported. These variants are correlated, so 50 records are not 50 independent production incidents. The final test was already visible during prior phases, and validation does not contain every ambiguity group. No real production-data generalization claim follows. Timing: 55 seconds.

## 5. Strong rules; a local-model baseline with room to improve

Source: experiments/PHASE0_REPORT.md. Historical Phase 0 test accuracy was 100% for the authored rules and 50% for Qwen3-1.7B. The rules exploit explicit diagnostic facts in this small synthetic corpus; their ceiling is not evidence of universal Kubernetes diagnosis. Their result remains an important comparator, rather than a baseline to hide. The model baseline showed that strict output checks and factual review were needed. Historical results are separated from the freshly measured final base control and from matched runtime comparisons. Timing: 45 seconds.

## 6. Input reduction did not improve final diagnosis accuracy

Source: experiments/PHASE1_REPORT.md. Context-v2 retained every original gold excerpt and removed only allowlisted supplied documentation/display notes. The selected candidate saved 34.75% of input tokens on test, but accuracy was 46% versus 50% for full original input. Median latency was similar and the candidate tail was worse. This is an important negative finding: evidence retention and smaller inputs are not sufficient to establish better diagnosis, factual support or speed. The LoRA experiment therefore kept full original inputs and isolated adaptation. Timing: 50 seconds.

## 7. One fixed LoRA experiment on the frozen train split

Sources: experiments/PHASE2_TRAINING_PROTOCOL.md, PHASE2_TRAINING_REPORT.md and configs/phase2-lora-v1.json. The base Qwen3-1.7B revision stayed frozen in BF16; 8,716,288 FP32 LoRA parameters trained across attention and MLP projections. Rank was 8, alpha 16 and dropout 0.05. AdamW learning rate was 2e-4, batch one with accumulation four and actual-size scaling for the two-row tail. Three epochs produced 39 updates and 150 visits. The assistant-answer-plus-EOS objective masked prompt loss, with no truncation, quantization or prompt/context changes. Training used only train scenarios. Timing: 55 seconds. For an adapted linear weight, the update is (alpha/r) BA: A and B are low-rank trainable matrices while W stays frozen. The tested inference path keeps the adapter unmerged. Method reference: Hu et al., LoRA (2021), arXiv:2106.09685.

## 8. Choose on validation; lock the adapter before test

Source: experiments/PHASE2_TRAINING_REPORT.md and the scientific/final locks. All 50 validation cases were scored for the fresh base and every epoch. Correct counts were 17, 17, 41 and 40; validity was 36, 25, 47 and 47. Epoch two won on the preregistered primary correct-count rule. The valid-output and earliest-epoch tie rules were not needed. We did not stop after a promising checkpoint, change the decoding cap, retrain after test or select by prose quality. The selected checkpoint inventory and complete execution source were hashed before new test generation. Timing: 55 seconds.

## 9. Measure the selected adapter once on all 50 test cases

Sources: experiments/PHASE2_FINAL_REPORT.md; experiments/reports/phase2-final-v1/. The fresh base scored 25/50 and the locked epoch-two adapter scored 41/50. Invalid outputs remain incorrect. The six-class macro-F1 values are 0.4821 and 0.8839; validity is 45/50 and 44/50. This is confirmation on the same previously visible synthetic test set, not a new blinded holdout. Show per-scenario regressions and ambiguity supports in the report rather than hiding them behind aggregate accuracy. Factual support is evaluated separately on the next slide. Timing: 60 seconds.

## 10. Correct labels and supported explanations are separate

Sources: experiments/PHASE2_FINAL_REPORT.md; experiments/reports/phase2-final-v1/. The preregistered outcome-stratified review covers 14 base and 14 adapter outputs, including invalid and ambiguous cases. Unsupported factual-claim flags are 8/14 versus 8/14. These are unweighted sample rates from a single agent, not independent human review or unbiased population hallucination estimates. Existing evidence IDs do not prove support. Review checks deeper causes, selected attempts, resource names and read-only recommendation safety. Any reused reference judgments are disclosed in the report after exact input/output equality checks. Timing: 60 seconds. Concrete example: the missing_config label is correct, but the root cause says renderer-settings is absent in demo-shared when the inventory says it exists there; the missing object is in demo-app. Another output assigns historical attempt-1 OOM to current attempt 3. These explain why category accuracy and factual support differ.

## 11. Report measured cost alongside diagnosis quality

Sources: experiments/PHASE2_FINAL_REPORT.md; experiments/reports/phase2-final-v1/. The benchmark uses eight previously fixed test cases, including a long-context case, with three repetitions per case/arm/mode: 96 measurements. Cold timing includes fresh imports, checks, model/adapter loading and prediction. Warm timing excludes loading and one discarded train warmup per arm. The p95 diamond is a tail percentile, not a confidence interval. Warm arms ran in separate base-then-adapter blocks because only one independent model fits comfortably; order, temperature, host and cache effects remain confounds. Cold arm order alternated. No optimizer was retained. Report output lengths and cold scopes separately. Timing: 65 seconds. Cold median/p95: base 18.75/21.12 seconds, adapter 29.43/52.05 seconds. Warm peaks are isolated inference allocations, not training reservations.

## 12. A reproducible result with explicit limits

Sources: experiments/PHASE2_FINAL_REPORT.md; experiments/reports/phase2-final-v1/. The measured final test accuracy was 50% for base and 82% for LoRA. The project contributes reproducible scenario-isolated data, strict output/evidence checks, a controlled adaptation comparison, factual review and measured runtime/memory. Context reduction gave a negative accuracy result despite token savings. Keep the limitations central: small synthetic correlated data, prior test visibility, single-agent review and warm-order confounding. Next experiments should broaden independent controlled-cluster snapshots and evaluate quantization separately before combining changes. Phase three has not been run. Timing: 55 seconds, then questions.

