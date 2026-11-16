# Method references and project evidence

External references explain the model/method; all reported outcomes come from
this repository's raw experiment artifacts. Charts preserve full denominators.

- Hu et al. (2021), [LoRA: Low-Rank Adaptation of Large Language Models](https://arxiv.org/abs/2106.09685).
- Qwen, [Qwen3-1.7B official model card](https://huggingface.co/Qwen/Qwen3-1.7B).
  Tested model/tokenizer revision: `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`.
- Hugging Face, [PEFT quicktour](https://huggingface.co/docs/peft/en/quicktour).
  Experiment runtime: PEFT 0.17.1; actual dependency/source locks are archived.

## Slide-to-evidence map

| Slides | Evidence |
| --- | --- |
| 1, 3 | [Code flow](../CODE_FLOW.md), [web boundary and serving](../docs/WEB_UI.md), strict schemas/prompts/worker source |
| 4 | [Original data/evaluation](../DATA_AND_EVALUATION.md), [Phase 0](../experiments/PHASE0_REPORT.md), [Phase 1](../experiments/PHASE1_REPORT.md) |
| 5, 11 | [Study A report](../experiments/PHASE2_FINAL_REPORT.md), [original evidence JSON](evidence.json), [sealed original archive](../experiments/reports/phase2-final-v1/) |
| 2, 6 | [Observed live failure and application checks](../docs/WEB_UI.md), [demo guide](DEMO.md); unscored, sanitized illustration |
| 7 | [V2 dataset](../data/abstention/README.md), [training protocol](../experiments/ABSTENTION_V2_TRAINING_PROTOCOL.md), [selected checkpoint](../experiments/configs/abstention-lora-v2-selected.json) |
| 8–9 | [Study B report](../experiments/ABSTENTION_V2_REPORT.md), [v2 evidence copy](abstention-v2-evidence.json), [sealed archive](../experiments/reports/abstention-lora-v2/), [attributed review](../experiments/reports/abstention-lora-v2/manual-baseline-review.json) |
| 10 | [Saved-replay walkthrough](DEMO.md), [v2 serving details](../docs/WEB_UI.md#abstention-trained-v2-backend); unscored |
| 12 | Both study reports and their limitations; [roadmap](../ROADMAP.md) for uncompleted work |

Study A: 50 original synthetic test records, prior visibility, original same-agent
14-case stratified review. Study B: 36 related views of 12 new scenarios,
shared families and same-author gold visibility, supplementary same-agent review
of 12 baseline outputs per arm. Neither is independent production validation.
The staging replay is a separate application demonstration, not another test score.
