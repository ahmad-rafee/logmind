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

## Abstention design (A1–A8, DECIDED)

This builds on protocol D4: withhold decisive reason evidence, use matched controls, and keep derived cases in their source's split. It reuses the v1 abstention-v2 conventions: `insufficient_evidence` with `uncertain=true`, one split per source, train-only targets.

- **A1 Construction (updated 28 Nov 2026; event rule superseded by A7).** One uniform, label-free transform **W** is applied to every withheld view; labels only decide eligibility. W removes: **decisive event rows only** (see A7; not all events); describe sections other than name, namespace, node, status and conditions; the nodes-table STATUS column; the services-table SELECTOR and PORT(S) columns; endpoint addresses (replaced by `<none>`/`<set>`); the resourcequota table. W keeps the pod table, alerts, log samples, the deployments/replicasets tables (M1 symptoms), and non-decisive (Normal) events. **Excluded from abstention:** all 8 `code_*` types, `pod/node_network_*` and `pod_cpu_overload` (decisive signal is in alerts or logs, which W keeps), `namespace_service_quota_exceeded` (missing Service plus `no such host` names the cause), and `volume_mount_permission_denied` (A7; its logs name the cause). No extra event-less answerable cases.
- **A2 Counts and controls.** About 1 abstention case per 3 eligible sources in each stratum, at most one derived case per source, chosen by a seeded round-robin over root-cause types then fault targets within each category. Derived cases inherit the source stratum. Expected about train 64, U-val 21, S-val 7, U-test 33, S-test 9 (Scheduling about a third). Every withheld case gets a **matched control**: same source, original label, removing about the same number of tokens from non-decisive text only (in order: GCE-metadata log lines, `Normal` events, describe boilerplate, healthy-service table rows). A pair is kept only if the control reaches at least 80% of W's removed tokens. A control must keep its source's M2/M3 coverage. **Controls are used in training and in evaluation.** The U-test and S-test abstention sets are built **once, at freeze**, by a command that prints counts only; nobody inspects test views (explicit exception to T1 / CLAUDE.md rule 2, approved 28 Nov 2026).
- **A3 Gold label.** `{"root_cause": "insufficient_evidence", "uncertain": true}`. The menu always lists it as the last entry.
- **A4 Validation (dev strata, before training).**
  1. Coverage: the checker treats W's removed components as absent. Pass (decisive-only): 100% of withheld cases have no *decisive* coverage from M2 onward (incl. M2a–c, M4). The strict (any remaining table or event counts as coverage) check is reported; residual table-level gaps on r21b (Infrastructure M2 ×3, Service_Routing M2c ×5; 91.2%) are accepted because the decisive-only check passes (A8). M0–M1 is a relative retention bar vs the same sources' originals, 95% (A7). Every control keeps its source's M2/M3 coverage.
  2. Retrieval: pass if gold is a clear top-1 (cosine margin at least 0.05) in at most 20% of withheld cases. The same-category top-3 rate is reported as weak evidence only (A7); it is not a pass bar. Retrieval acc@1 is 0.134 on normal views.
  3. Base model (G4): gold named in under about 30% of withheld U-val/S-val cases **and** withheld accuracy at most half the accuracy on the same sources' originals. If not, fix the rules, not individual cases.
  4. Ahmad's audit: 30 withheld dev cases (5 per eligible category, at least 2 from U-val) plus 10 matched controls, shuffled, answers hidden, separate answer key. Pass: at least 25 of 30 withheld judged ambiguous; controls should mostly be judged decidable.
- **A5 Metrics.**
  - Abstention precision, recall and F1.
  - False-abstention rate on normal cases and on matched controls, reported separately.
  - Accuracy@1 on answered cases.
  - A risk–coverage curve with AURC, scored by the log-probability of the `insufficient_evidence` choice.
  - **Format-shortcut baselines** (A8), reported beside every abstention metric, both vs controls and vs all originals: no Warning events, no events, event count, and view tokens. Abstention results are labeled as confounded by Warning presence.
  - All of the above per category and per U/S stratum, with category composition shown (Code/Performance never abstain).
- **A7 Amendments (28 Nov 2026, Ahmad).** After the first dev build, A4 checks showed W (which removed all events) made "abstain iff no event observations" a near-perfect shortcut (F1 0.93 vs controls). Amended: (1) **W strips only the decisive event rows** (reason/message text that reveals the root cause), so withheld views still contain events; all other W removals in A1 are unchanged, and the no-events baseline plus an event-count / view-length baseline are reported. If any trivial baseline reaches F1 of about 0.75 or more for withheld vs controls, stop and decide before using the sets. (2) `volume_mount_permission_denied` is excluded from abstention (its logs name the cause). (3) A4 check 2 (same-category top-3 retrieval) is accepted as weak evidence only; the clear-top-1 criterion stays a pass bar. (4) The M0–M1 symptom-coverage bar is relative: withheld coverage vs the same sources' original coverage, not an absolute 95%.
- **A6 Limitation.** Labels are constructed by removing evidence, not observed. Ambiguity is checked only automatically plus by a single-reviewer audit. W strips only decisive event rows (A7), not all events; the remaining format shortcut is Warning presence (A8). Faults are injected. The claim is "declines when decisive evidence is missing", not calibrated real-world uncertainty.
- **A8 Decision (28 Nov 2026, 02:27 Zurich, Ahmad).** The no-Warning shortcut after A7 (F1 0.933 vs controls) is accepted as-is. No further changes to W. Report the trivial baselines (no-Warning, no-events, event count, view tokens; vs controls and vs all originals) beside every abstention metric, and label abstention results as confounded by Warning presence. The strict A4.1 table-level gaps on r21b (Infrastructure M2 ×3, Service_Routing M2c ×5; 91.2% vs a 100% bar) are accepted because the decisive-only check passes. Use the r21b sets and generate the audit pack.

## Gates

- **G4:** base model with the full menu on U-val, S-val and abstention-val (L4). Check JSON validity and compare against retrieval acc@1 **0.134** (U-val + S-val, split r2.1; the earlier 0.294 and the r2.1 figure 0.297 pool train with validation). Also feeds A4 step 3 (including the withheld-vs-original accuracy condition).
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
