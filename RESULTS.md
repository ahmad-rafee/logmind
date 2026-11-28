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

## Abstention dev build and A4 checks 1-2 (run m1-abstention-dev-r21, seed 20261128) - SUPERSEDED by m1-abstention-dev-r21b (A7)

Superseded: W removed all events there, which made the no-events baseline a near-perfect shortcut. Kept for history.

Transform W, matched controls (same source, original label), dev strata only; no model inference. Config
`experiments/configs/cloudops-abstention-dev-r21.json`, manifest `data/cloudops/abstention_dev_manifest.json`
(cases sha256 `17af3141...`). Test abstention sets are not built yet (freeze, task 7).

| Run ID | Item | Value |
|---|---|---|
| m1-abstention-dev-r21 | Pairs (withheld + control) | train 64, U-val 21, S-val 7 (92 total) |
| m1-abstention-dev-r21 | Per category (pairs) | Scheduling 36, Service_Routing 13, Admission 12, Runtime 12, Infrastructure 10, Startup 9 |
| m1-abstention-dev-r21 | Pairs dropped | 7 by the 80% control-size fallback, 6 by the control coverage invariant |
| m1-abstention-dev-r21 | Control size / W size | min 0.812, median 1.017, max 1.118 |
| m1-abstention-dev-r21 | A4.1 no coverage from M2 on (strict) | 88.0% of 92 (bar 100%): FAIL (Infrastructure M2 3, Service_Routing M2c 5, Startup M2 3) |
| m1-abstention-dev-r21 | A4.1 same, decisive-only | 96.7% (bar 100%): FAIL (Startup M2 3) |
| m1-abstention-dev-r21 | A4.1 M0-M1 still covered, per case | 90.2% (bar 95%): FAIL as worded; per milestone, 100% of those covered in the originals are retained |
| m1-abstention-dev-r21 | A4.1 controls keep source M2/M3 coverage | 0 violations: PASS |
| m1-abstention-dev-r21 | A4.2 gold clear top-1 (margin 0.05) | 0.0% (bar at most 20%): PASS; plain top-1 8.7% |
| m1-abstention-dev-r21 | A4.2 at least 2 same-category types in top-3 | 30.4% (bar at least 80%): FAIL; 21 types fail individually |
| m1-abstention-dev-r21 | Format baseline "abstain iff no event", vs withheld + controls | recall 1.000, precision 0.876, F1 0.934, false abstention on controls 14.1% |
| m1-abstention-dev-r21 | Same, vs all 387 dev originals | recall 1.000, precision 0.453, F1 0.624, false abstention 28.7% |

Notes:
- No type was added to the exclusion list: no type fails the clear-top-1 criterion, and the literal per-type rule on the
  same-category criterion would remove 21 of the eligible types and still not reach 80%. Needs Ahmad's decision.
- The check-1 gaps come from W keeping symptom tables, and from `volume_mount_permission_denied` log samples that name the cause.
- The no-events baseline separates withheld cases from controls almost perfectly (A5/A6 confound).
- SUPERSEDED (r21, all-events-removed sets; use the r21b pack below). Audit pack (A4.3 check 4): `experiments/runs/m1-abstention-dev-r21/audit/audit_pack.md` with the separate key
  `audit_answer_key.json` (30 withheld, 5 per eligible category, 5 from U-val; 10 controls; shuffled A01-A40).

## Abstention dev rebuild under A7/A8 (run m1-abstention-dev-r21b, seed 20261128) - CURRENT, CONFOUNDED BY WARNING PRESENCE

W strips only decisive event rows (global lexicon: 37 failure reasons + 21 message cues + every Warning row), routine events
stay; `volume_mount_permission_denied` excluded; controls remove the same number of routine event rows W removed. Dev strata, no
model inference. Config `experiments/configs/cloudops-abstention-dev-r21b.json`, manifest
`data/cloudops/abstention_dev_r21b_manifest.json` (cases sha256 `a0725016...`). The stop rule tripped; Ahmad accepted the shortcut as-is (A8, 28 Nov 02:27), so W is unchanged and the audit pack was generated. **All abstention results on r21b are confounded by Warning presence** and must be reported beside the baselines below.

| Run ID | Item | Value |
|---|---|---|
| m1-abstention-dev-r21b | Pairs | train 63, U-val 21, S-val 7 (91 total) |
| m1-abstention-dev-r21b | Per category (pairs) | Scheduling 36, Service_Routing 13, Admission 12, Runtime 12, Infrastructure 10, Startup 8 |
| m1-abstention-dev-r21b | Pairs dropped | 6 by the 80% fallback, 0 by the coverage invariant |
| m1-abstention-dev-r21b | Control size / W size | min 0.908, median 1.020, max 1.118 |
| m1-abstention-dev-r21b | A4.1 no coverage from M2 on, strict | 91.2% of 91 (bar 100%): FAIL (Infrastructure M2 3, Service_Routing M2c 5) |
| m1-abstention-dev-r21b | A4.1 same, decisive-only | 100.0% (bar 100%): PASS |
| m1-abstention-dev-r21b | A4.1 relative M0-M1 retention | 100.0% (bar 95%): PASS; per-case all-M0/M1 covered 90.1% withheld vs 90.1% originals |
| m1-abstention-dev-r21b | A4.1 controls keep source M2/M3 coverage | 0 violations: PASS |
| m1-abstention-dev-r21b | A4.2 gold clear top-1 (margin 0.05) | 0.0% (bar at most 20%): PASS; plain top-1 15.4% |
| m1-abstention-dev-r21b | A4.2 same-category top-3 | 26.4% (80% bar; weak evidence only per A7) |
| m1-abstention-dev-r21b | Event validator | 9 hits of 252 late evidence patterns in remaining events; all are resource names (service/node) matching routine ScalingReplicaSet/Scheduled rows, none are failure text |
| m1-abstention-dev-r21b | Baseline no-Warning events, vs controls | P 0.875 / R 1.000 / F1 0.933; false abstention on controls 14.3% |
| m1-abstention-dev-r21b | same, vs all 387 dev originals | P 0.408 / R 1.000 / F1 0.580; false abstention 34.1% |
| m1-abstention-dev-r21b | Baseline no events, vs controls | P 0.745 / R 0.418 / F1 0.535; false abstention on controls 14.3% |
| m1-abstention-dev-r21b | same, vs all 387 dev originals | P 0.255 / R 0.418 / F1 0.317; false abstention 28.7% |
| m1-abstention-dev-r21b | Baseline event count (best threshold <= 48; optimistic), vs controls | P 0.503 / R 1.000 / F1 0.669; false abstention on controls 98.9% |
| m1-abstention-dev-r21b | same, vs all 387 dev originals | P 0.219 / R 1.000 / F1 0.360; false abstention 83.7% |
| m1-abstention-dev-r21b | Baseline view tokens (best threshold >= 3286; optimistic), vs controls | P 0.514 / R 0.989 / F1 0.677; false abstention on controls 93.4% |
| m1-abstention-dev-r21b | same, vs all 387 dev originals | P 0.189 / R 0.989 / F1 0.317; false abstention 100% |
| m1-abstention-dev-r21b | Paired: withheld shorter than its control / fewer events | 2.2% / 56.0% of 91 pairs |

Notes:
- A8: the no-Warning shortcut is accepted. Strict A4.1 table-level gaps are accepted because decisive-only passes.
- Audit pack (r21b): `experiments/runs/m1-abstention-dev-r21b/audit/audit_pack.md`, key `audit_answer_key.json` (30 withheld, 5 per
  eligible category, 5 from U-val; 10 controls; shuffled A01-A40).
- The no-events shortcut is gone (F1 0.535) but the lexicon treats every Warning as decisive, so the withheld views contain no Warning
  row while controls and most originals do: "no Warning events" separates the classes (F1 0.933).
- Event-count and token-count baselines fit one threshold on the same data (optimistic) and stay below 0.75.
- The strict check-1 gaps are table-level (Infrastructure M2, Service_Routing M2c), not events.
