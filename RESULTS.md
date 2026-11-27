# LogMind v2 results (single log; one row per result)

Dev strata only (train, U-val, S-val) until the locked test run. Split revision r2.1 (held-out cap applied:
train 290, U-val 73, S-val 24; U-test 122 and S-test 25 untouched). Cloud-OpsBench pinned at `ec1d4f38`.
Run folders are in `experiments/runs/<run id>/` (gitignored; each has a `manifest.json` with the commit,
data hashes and model revision). No model has been run yet; every row below is a non-model baseline or a
tokenizer measurement. Chance for a 48-type menu is 1/48 = 0.021.

## Dev baselines (commit 8ca813d)

| Run ID | Arm | Stratum | n | Result |
|---|---|---|---:|---|
| m1-retrieval-r21 | TF-IDF retrieval over the 48 definitions | U-val | 73 | acc@1 0.068, acc@3 0.233 |
| m1-retrieval-r21 | same | S-val | 24 | acc@1 0.417, acc@3 0.500 |
| m1-retrieval-r21 | same | U-val + S-val (evaluation strata) | 97 | acc@1 0.134, acc@3 0.299, within-category@1 0.175 |
| m1-retrieval-r21 | same | train + U-val + S-val (continuity with the earlier 0.294) | 387 | acc@1 0.297, acc@3 0.421, within-category@1 0.437 |
| m1-coarse-r21 | Coarse-category rules (extended), 8 categories | U-val | 73 | accuracy 0.836, macro-F1 0.577 |
| m1-coarse-r21 | same | S-val | 24 | accuracy 0.958, macro-F1 0.711 |
| m1-coarse-r21 | same | U-val + S-val | 97 | accuracy 0.866, macro-F1 0.758 |
| m1-coarse-r21 | same | train + U-val + S-val | 387 | accuracy 0.845, macro-F1 0.810 |

Notes:
- The 0.294 retrieval figure quoted in `DECISIONS.md` (G4) pooled the train stratum with the validation strata
  (n = 391, before the cap). The comparison that matters for G4 is the evaluation strata: **0.134 acc@1 on
  U-val + S-val** (0.068 U-val, 0.417 S-val). Retrieval does not train, so train cases are only a continuity check.
- The coarse rules predict the fault category, not a root cause. They are a reference for the derived coarse
  accuracy of later arms, not a competing root-cause baseline.
- Both baselines are scored against the 48 types only; `insufficient_evidence` is not a retrieval target.

## Prompt lengths (commit 8ca813d, prompt version `cloudops-menu-stage1-v2`)

Tokens with the pinned Qwen3 tokenizer (snapshot `70d244cc`), chat template, generation prompt and, for
training, the completion. Train: sampled train-types-only menus (seed 7). Eval: the one fixed 48-type menu plus
the `insufficient_evidence` line.

| Run ID | Arm | n | median | p90 | max | over 8,192 | over 16,384 |
|---|---|---:|---:|---:|---:|---:|---:|
| m1-lengths-r21 | Train (sampled menus) | 290 | 5,674.5 | 10,383 | 22,884 | 17.9% | 2.8% (8 cases) |
| m1-lengths-r21 | Eval (U-val + S-val, full menu) | 97 | 7,131 | 10,855 | 16,203 | 37.1% | 0.0% (0 cases) |

Over 8,192 by training category: Infrastructure 12/21, Performance 7/12, Scheduling 14/67, Code 7/74,
Startup 7/25, Admission 4/40, Runtime 1/26, Routing 0/25. The longest eval sequence (16,203) is 181 tokens
under the 16,384 ceiling.
