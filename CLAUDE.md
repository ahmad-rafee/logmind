# CLAUDE.md: LogMind (MSGAI26 course project)

**What this is:** read-only Kubernetes incident diagnosis with Qwen3-1.7B. The model reads a kubectl snapshot view plus a menu of root-cause definitions. It outputs one root cause, or `insufficient_evidence` with `uncertain=true`. It is adapted with LoRA and optimized with 4-bit NF4 quantization and prefix KV caching.

**Final scope:**
- Main study is v2 on Cloud-OpsBench Online Boutique (branch `methodology-v2`).
- v1 synthetic (tag `synthetic-v1-final`) is "Study A": existing results only, never re-run.
- Report (7–8 pages, ICML template) and 20-minute talk are due **15 Dec 2026**.

**Source of truth:** `DECISIONS.md`, with all items decided on 27 Nov 2026. Read it before every task. Protocol details: `experiments/METHODOLOGY_V2_PROTOCOL.md` and `experiments/METHODOLOGY_V2_TRAINING_DESIGN.md`. Where they disagree, `DECISIONS.md` wins.

## Hard rules
1. No new phases, scope, arms, datasets or D-numbers without Ahmad's explicit OK. If something seems needed, propose it and stop.
2. Test strata (`U-test`, `S-test`, abstention-test) are used **once per arm, only after the selection lock**. Development code reads `DEV_STRATA` only (`src/logmind/cloudops_split.py`).
3. Evaluation uses **one fixed menu order** (needed for prefix caching). Training menus stay train-types-only (leakage rule, `tests/test_cloudops_prompt.py`).
4. No web UI or showcase work (`src/logmind/web/` is frozen). Don't change v1 data (`data/frozen/v1`, `data/abstention/v2`) or sealed archives under `experiments/reports/`.
5. Don't create new report or protocol files. Update `DECISIONS.md`, and record every result as a row in a single `RESULTS.md`.
6. Every experiment gets one config in `experiments/configs/` and one run folder in `experiments/runs/<id>/` (gitignored). Each run folder holds a manifest with the git commit, data hash, model revision (Qwen3 snapshot `70d244cc…`), GPU, precision and seed.

## Compute
- **Colab Pro (L4 24 GB, bf16):** full-view baselines, LoRA training (two adapters: with and without abstention), and the locked test run. Colab only computes; decisions and commits stay local.
- **Laptop RTX 5060 8 GB:** debugging, small dev runs, and 4-bit full-view inference with prefix-cache benchmarks.

## Milestones (current: **M0**)

| M | Dates | Done when |
|---|---|---|
| M0 | 27–28 Nov | `DECISIONS.md` and `CLAUDE.md` committed; `master` and `methodology-v2` pushed; Cloud-OpsBench moved to `~/data/cloudops-bench`; `RESULTS.md` created |
| M1 | 29 Nov – 2 Dec | v2 data frozen with checksums; abstention cases and matched controls built (A1–A2); G4 base run on dev strata; A4 checks passed, including Ahmad's 30-case audit; dev baselines in `RESULTS.md` |
| M2 | 3–7 Dec | G1 passed; both adapters trained on L4; epoch selected on validation and locked; one test run of all arms; results in `RESULTS.md` |
| M3 | 7–10 Dec | 4-bit and prefix-cache runs (G3); risk–coverage curves; Pareto table and figures |
| M4 | 10–14 Dec | Report PDF with summary figure, deck, README cleanup; repo link works |

## Working style
- For each task: propose a short plan, then **wait for approval** before running anything costly (GPU, Colab, long jobs).
- Small, focused commits with clear messages.
- **Ask before** pushing, deleting files, rewriting history, or spending Colab compute units.
- Report results with numbers and the run ID. Never claim something you didn't run.

## Where things are
- v2 code: `src/logmind/cloudops_{view,prompt,split}.py` and `scripts/cloudops_*.py`.
- v2 data artifacts: `data/cloudops/` (`split_assignment.json` r2, `root_cause_menu.json`; `label_mapping_d2.json` is stale).
- **Cloud-OpsBench** (MIT, pinned commit `ec1d4f38b952a4dcb057af094290b4d35128c100`, ~4 GB, not vendored): `/home/ahmad/data/cloudops-bench` (`~/data/cloudops-bench`). Moved there from `/tmp` on 27 Nov 2026. Scripts take it via `--repo` / `--benchmark` (no hard-coded path).
- v1 (Study A): `data/frozen/v1/`, `data/abstention/v2/`, `experiments/PHASE*_REPORT.md`, `experiments/ABSTENTION_V2_REPORT.md`.
- Checks: `make check` (lint, format, tests). Python 3.12 via `uv`.
