# Method references and project evidence

- Hu et al. (2021), [LoRA: Low-Rank Adaptation of Large Language Models](https://arxiv.org/abs/2106.09685). Original adaptation method; this project measured an unmerged FP32 adapter on a BF16 base.
- Qwen, [Qwen3-1.7B official model card](https://huggingface.co/Qwen/Qwen3-1.7B). Tested model/tokenizer revision: `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`; the experiment did not track a mutable latest revision.
- Hugging Face, [PEFT quicktour](https://huggingface.co/docs/peft/en/quicktour). Implementation used PEFT 0.17.1 with the exact runtime lock captured in the archives.
- [Final results and limitations](../experiments/PHASE2_FINAL_REPORT.md), [training and validation](../experiments/PHASE2_TRAINING_REPORT.md), [context reduction](../experiments/PHASE1_REPORT.md), [original baselines](../experiments/PHASE0_REPORT.md).
- [Dataset and evaluation policy](../DATA_AND_EVALUATION.md), [factual-review rubric](../experiments/REVIEW_PROTOCOL.md), [final execution amendment](../experiments/PHASE2_FINAL_EXECUTION.md), [exact presentation evidence](evidence.json).

External references describe methods/models. All reported LogMind outcomes come
from this repository's raw experiment artifacts, not from those papers or model
cards. Presentation charts use the exact evidence JSON; all invalid outputs stay
in the full denominator.
