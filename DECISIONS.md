# LogMind: decision log (methodology v2)

Rev 4. **All items DECIDED by Ahmad on 27 Nov 2026.** Report and talk due **15 Dec 2026**. D1–D3 and D5–D7 are already resolved in `experiments/METHODOLOGY_V2_PROTOCOL.md`. This file is the source of truth. Changes need Ahmad's explicit OK.

## Decisions

| ID | Decision | Status |
|---|---|---|
| S1 | Main study is v2 on Cloud-OpsBench Online Boutique. v1 synthetic is "Study A", a pilot that includes abstention-v2. | DECIDED |
| S2 | Colab Pro (L4, 24 GB, bf16) for baselines, LoRA training and the locked test run. RTX 5060 8 GB laptop for debugging and 4-bit runs. | DECIDED |
| D4/D11 | Build within-category evidence-withholding abstention cases from Boutique and include them in LoRA training (A1–A6). | DECIDED |
| D9 | Full view is the main arm: a 16,384-token prompt ceiling with a fixed **14,000-token view budget** (decided 27 Nov 2026), the same for every arm and stratum. Views over budget are cut in this order, stopping when they fit: (1) describe at most 3 abnormal pods instead of 5 (existing ranking); (2) keep the 30 newest events, deduplicated; (3) drop low-information `describe` sections (Labels, Annotations, Volumes, QoS Class, Tolerations); (4) log patterns for at most 3 services, 3 samples each; (5) middle-cut the largest describe/event/log observations (keep 60% head, 40% tail, `[truncated N tokens]` marker). Never touched: pod table, alerts, namespace tables. Deterministic and label-free; re-run the coverage checker on truncated views; truncation counts per stratum go in `RESULTS.md`. Implemented in task 7. The token-budgeted view (G2) is stretch only. 4-bit 1.7B with the full view fits on the laptop (est. ~1.2 GB weights + ~1.8 GB KV at 16k). | DECIDED |
| D10 | Category-given menu arm dropped. | DECIDED |
| D14 | Qwen3-1.7B only. 4B scaling point dropped. | DECIDED |
| C1 | No-abstention LoRA control kept, to isolate the effect of the abstention data. Drop it only as a last resort if M2 slips badly. | DECIDED |
| T1 | Test strata are used once per arm, in one locked run, after selection is frozen. | DECIDED |
| D8 | Targets are root cause or `insufficient_evidence` only. No gold evidence exists, so v2 evidence grounding is a stated limitation. | DECIDED |
| D12 | Inference optimization: 4-bit NF4 quantization of base + LoRA, plus prefix KV caching of the system+menu prefix. Report quality, time to first token, tokens/s and peak memory against BF16. Needs **one fixed evaluation menu order**, because the draft's per-case shuffle breaks the shared prefix. Check position bias on validation with one alternative order. | DECIDED |
| D15 | v1 BF16 LoRA recipe (r8, α16, dropout 0.05, accumulation 4, seed 42), 3 epochs, epoch chosen on validation (U, S and abstention-val). Single seed, disclosed. Every run folder records GPU, commit, data hash and model revision. | DECIDED |
| L1 | Ruff long-line rule (E501) is ignored per file for `scripts/cloudops_*.py`, `src/logmind/cloudops_*.py` and `tests/test_cloudops_*.py` (`pyproject.toml`, commit e32f676). Accepted 27 Nov 2026. | DECIDED |
| D16 | Move the Cloud-OpsBench clone out of `/tmp` (done 27 Nov: `~/data/cloudops-bench`). Mark `label_mapping_d2.json` as stale. Stale-event filtering and the Code/Performance metrics audit become limitations. | DECIDED |

**D13 evaluation sets:**
1. v1 synthetic test (existing).
2. v1 abstention-v2 test (existing).
3. Boutique U-test.
4. Boutique S-test.
5. v2 abstention test.

**Arms on 3–5:** retrieval, base, LoRA without abstention, LoRA with abstention, LoRA-with-abstention in 4-bit (with and without the prefix cache). All arms use the full view.

## Abstention design (A1–A6, DECIDED)

This builds on protocol D4: withhold decisive reason evidence, use matched controls, and keep derived cases in their source's split. It reuses the v1 abstention-v2 conventions: `insufficient_evidence` with `uncertain=true`, one split per source, train-only targets.

- **A1 Construction.** Use the milestone-to-view mapping in `scripts/cloudops_view_coverage.py` to remove the observations carrying M2 (reason) and M3 (configuration) evidence, plus any remaining line that names the mechanism. Keep M1 symptoms (pod table, status, alerts). Exclude and list types whose symptom names the cause (for example the image reference in `ErrImagePull`).
- **A2 Counts.** About 1 abstention case per 3 normal cases in each stratum, stratified by category, with at most one derived case per source case. Approximate counts: train ~95, U-val ~24, S-val ~8, U-test ~40, S-test ~8. Each derived case inherits its source's stratum, so nothing leaks. Every withheld case gets a matched normal control: same source, same-size removal of non-decisive text, original label.
- **A3 Gold label.** `{"root_cause": "insufficient_evidence", "uncertain": true}`. The menu always lists it.
- **A4 Validation (dev strata, before training).**
  1. The coverage checker shows M2/M3 evidence absent.
  2. Retrieval: the gold type is no longer a clear top-1, and at least 2 siblings are in the top-3.
  3. The base model (G4) names the gold type in under about 30% of cases. If not, fix the rules, not individual cases.
  4. Ahmad audits 30 stratified cases; at least 25 must be judged ambiguous.
- **A5 Metrics.**
  - Abstention precision, recall and F1.
  - False-abstention rate on normal cases and on matched controls, reported separately.
  - Accuracy@1 on answered cases.
  - A risk–coverage curve with AURC, scored by the log-probability of the `insufficient_evidence` choice.
  - All of the above per category and per U/S stratum.
- **A6 Limitation.** Labels are constructed by removing evidence, not observed. Ambiguity is checked only automatically plus by a single-reviewer audit. Faults are injected. The claim is "declines when decisive evidence is missing", not calibrated real-world uncertainty.

## Gates

- **G4:** base model with the full menu on U-val, S-val and abstention-val (L4). Check JSON validity and compare against retrieval acc@1 **0.134** (U-val + S-val, split r2.1; the earlier 0.294 and the r2.1 figure 0.297 pool train with validation). Also feeds A4 step 3.
- **G1:** LoRA memory probe on L4 at 16k. On the laptop, measure 4-bit full-view inference memory.
- **G3:** latency and memory at about 7k tokens: L4 BF16 vs laptop 4-bit, with and without the prefix cache.
- **G2:** budgeted view. Stretch only, after M3.

## Milestones

- **M0 (27–28 Nov):** accept this log. Push both branches. Move the dataset out of `/tmp`. Add `CLAUDE.md`.
- **M1 (29 Nov – 2 Dec):** freeze v2 data. Build the abstention cases and controls (A1–A2). Run G4 and A4, including Ahmad's 30-case audit. Finish the dev baselines table. (Quiz 3 is the week of 1 Dec.) If A4 fails, train without abstention and keep the abstention set as evaluation-only while the rules are fixed.
- **M2 (3–7 Dec):** G1. Train 2 adapters on L4 (with and without abstention). Select on validation, lock, then one test run of all arms on sets 3–5.
- **M3 (7–10 Dec):** 4-bit and prefix-cache runs (D12, G3), risk–coverage curves, Pareto table and figures. G2 only if time remains.
- **M4 (10–14 Dec):** 7–8 page ICML report with summary figure, 20-minute deck, README cleanup. Submit by 15 Dec.

## Scope freeze: not doing

- Category-given menu arm (D10).
- Qwen3-4B or any other model size (D14).
- Token-budgeted view, unless M3 finishes early (D9).
- Train-Ticket stratum.
- Web UI or live-Kubernetes showcase work. The demo is frozen.
- Package refactor, unless M4 has slack.
- Stage-2 evidence/explanation targets.
- Re-running v1.
- Multi-seed runs, vLLM or serving work.
- New lock/verify ceremony. One manifest per run is enough.

## Reference: v1 abstention-v2 (Study A, `experiments/ABSTENTION_V2_REPORT.md`)

36 synthetic test views: 18 failure, 18 abstention. Raw outputs.

| Arm | Category correct /36 | Failure correct /18 | Correct abstentions /18 | Normal-target failure claims /12 |
|---|---|---|---|---|
| base | 14 | 14 | 0 | 9 |
| old LoRA (Phase 2) | 18 | 14 | 4 | 6 |
| new LoRA (abstention-v2) | 35 | 17 | 18 | 0 |

"35/36 vs 18/36" is overall category accuracy. "18/18 vs 4/18" is correct abstentions on the 18 abstention views.
