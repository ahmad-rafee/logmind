# Methodology v2 protocol (DRAFT, not frozen)

Status: **draft for review**. Nothing here has been run against model outputs. The v1 synthetic
methodology is frozen at git tag `synthetic-v1-final` (commit 23a73e0); v1 results are not
comparable to v2 results and must be reported as a separate row, never as a baseline.

## Why change

v1 used 150 template-generated records with pre-parsed observations. Rules scored 100% on it,
which says more about the generator than the task, and the set is too small for stable
estimates. v2 uses injected-fault snapshots on real Kubernetes with raw `kubectl` text.

## Scope of the first v2 freeze

**Online Boutique only.** Train-Ticket (204 cases) is deferred and will be added later as a
separate, harder stratum. Reason (measured, see below): a namespace-wide view is about 2k tokens
for Boutique but 15k to 30k tokens for Train-Ticket, which a 1.7B model cannot be trained and
served on comfortably. Consequences: Runtime covers only probe and memory-limit faults (the MySQL,
DB and sidecar faults are Train-Ticket only), Startup excludes `missing_secret_binding`, and
Service_Routing excludes the gateway and DNS faults. Reports must state this restriction.

## Source data

- Cloud-OpsBench (MIT license), <https://github.com/LLM4Ops/Cloud-OpsBench>, pinned to commit
  `ec1d4f38b952a4dcb057af094290b4d35128c100` (2026-11-03). 754 cases, 57 root causes in total;
  550 Online Boutique cases are used in this freeze.
- Faults are **injected**, not organic production incidents. Reports must say so.
- Snapshots contain raw `kubectl get/describe` output, per-service logs, alerts and metrics.
- The repository is ~4 GB. It is not vendored; the loader will download the pinned commit and
  verify per-case checksums.

## Labels

- Primary label (superseded below): fine-grained `root_cause` (48 Boutique types), chosen by decision D5.
- Coarse category (`fault_taxonomy`) is derived from the menu entry and reported as a secondary,
  easy tier beside the trivial baseline.
- `insufficient_evidence` abstention is in scope (see D4).

## Scope (decision D1: all 8 Boutique categories)

Decided after the trivial-baseline finding below: the headline covers all 8 Boutique categories
(Admission, Scheduling, Startup, Runtime, Service_Routing, Application_Code_Defect, Performance,
Infrastructure; 550 cases). The earlier Tier A (five pod-level categories, 383 cases) remains a
reportable subset because the split assignment keeps the `tier` field. The evidence-availability
audit for the three added categories is still outstanding: the view carries alerts, node and
pod state but not metrics or source code, so Code and Performance rest on alert text.

## Split rule (revision r2, decisions D6 and D7)

Two held-out strata, assigned from label fields only by `scripts/cloudops_split.py` (output
`data/cloudops/split_assignment.json`, lookup helper `src/logmind/cloudops_split.py`). Boutique only.

- **U, unseen type.** Whole root-cause types are held out for validation and test, because cases of one
  type are repeated injections that would leak across a case-level split. Rules, fixed before the draw:
  an explicit family map groups sibling types (quota, probe, image, placement, capacity, storage,
  service_config, code, infra, perf_pod, perf_node; single-member types such as
  `container_memory_limit_too_low`, `missing_service_account`, `volume_mount_permission_denied` stay in
  train); a held-out type needs a family of at least 2 and at least one sibling must remain in train;
  test types need at least 8 cases and validation types at least 4; one held-out type per split per
  category, two for categories with 12 or more types; test slots are filled before validation slots;
  each category keeps at least 40% of its cases in train, so validation may get no unseen type in small
  categories (Startup has none). Held-out types are capped at 20 cases at load time.
- **S, seen type, unseen target.** For train types with at least 8 distinct fault targets, one target
  (two when there are at least 10) is held out for validation and for test, skipped when the category's
  train share would fall below 40%. Types with a single target (the five namespace quota types) or few
  targets (Code, Infrastructure, PVC types) cannot join S; 12 of 31 train types qualify. This stratum
  separates "cannot diagnose unseen types" from "cannot diagnose at all".
- Only label fields (`metadata.json`) are read; no model output or evidence text; seed 20261125
  is the same as the earlier revision (not re-drawn to change the outcome).

Resulting cases (after cap):

| Stratum | Cases | By category |
| --- | ---: | --- |
| train | 290 | Admission 40, Code 74, Infra 21, Performance 12, Runtime 26, Scheduling 67, Routing 25, Startup 25 |
| U-val | 73 | Admission 4, Code 8, Infra 8, Performance 4, Runtime 5, Scheduling 36, Routing 8 |
| U-test | 122 | Admission 10, Code 16, Infra 11, Performance 11, Runtime 8, Scheduling 38, Routing 8, Startup 20 |
| S-val | 24 | Admission 2, Performance 1, Runtime 3, Scheduling 7, Routing 7, Startup 4 |
| S-test | 25 | Admission 2, Performance 1, Runtime 3, Scheduling 8, Routing 6, Startup 5 |

Held-out unseen types:

| Category | Validation | Test |
| --- | --- | --- |
| Admission | namespace_storage_quota_exceeded | namespace_cpu_quota_exceeded |
| Code defect | code_wrong_argument_order | code_excessive_file_reads |
| Infrastructure | kube_proxy_unavailable | kube_scheduler_unavailable |
| Performance | node_network_packet_loss | pod_cpu_overload |
| Runtime | liveness_probe_incorrect_timing | liveness_probe_incorrect_protocol |
| Scheduling | pod_anti_affinity_conflict, taint_toleration_mismatch | memory_capacity_mismatch, node_affinity_mismatch |
| Service_Routing | service_protocol_mismatch | service_env_var_address_mismatch |
| Startup | (none) | incorrect_image_reference |

Disclosures and limits:

- The rules were revised after seeing one trial draw's counts (thin Startup train, tiny S stratum),
  which are label counts, not model output; the seed was not changed. Earlier assignments are in git
  history (`249974a`, `7e2c77c`). No model output has been seen.
- Held-out types are **unseen variants of known mechanisms** by design (a sibling stays in train).
  Novel-mechanism generalization (OOM, service account, volume permissions) is not tested; those types
  stay in train. A separate novel-mechanism stratum is possible later.
- Cells are tiny: Runtime U-test is 8 cases from one type, Routing 8, Performance train is 12 cases and
  U-val 4, S-val/test hold 24-25 cases over 12 types. Report per-type and per-category results,
  clustered by root cause; no single-number claims.
- All dev tooling reads only train, U-val and S-val; U-test and S-test are reserved for the locked run.

## Model input (draft view v2, implemented)

`src/logmind/cloudops_view.py::build_view` returns a v1 `PromptInput` (chunked `Observation`s with
evidence IDs). It reads only `raw_data/` and the cached tool outputs, never `metadata.json` or
`process-label/`, and case IDs are opaque hashes (directory names carry the category).
Components: pod table (one row per observation), bounded events (the snapshot's cached
`tail -n 20/50` variant, else the 50 most recent rows of the full dump), alerts, namespace tables
for deployments, replicasets, services (wide, with selectors), endpoints, nodes and resource quotas, `describe` for up
to 5 abnormal pods (chunked by section, one observation per event row), and up to 5 services'
cached error-log summaries. The failing object is not pre-selected (D3). Raw case data has a median of
~0.9 MB, so the full snapshot is never passed. Covered by `tests/test_cloudops_view.py`.

## Metrics

Macro-F1 over the 8 coarse categories as one headline (with the trivial baseline beside it), with accuracy, per-class
support, confusion matrix, and **per-held-out-type** results. Strict-schema validity and
evidence-ID checks carry over from v1 unchanged. Report case counts and root-cause counts
together. The Tier A test set has 82 cases from 8 held-out types, with Runtime (9 cases) and
Service_Routing (8 cases) each resting on one type, so no single-number claims are supported;
confidence intervals must be clustered by root cause.

## Known limitations

- Each category's test score rests on one or two fault types; Runtime and Service_Routing test
  sets are 8 to 9 cases.
- Sibling types remain in train (e.g. other quota types for Admission), so transfer is easier
  than for a truly novel mechanism.
- One application (Online Boutique); generalization to other applications is untested until the
  Train-Ticket stratum is added.
- Snapshot events can be stale leftovers from earlier injections (see measurement).
- Injected faults on a lab cluster; text style may differ from production.

## Decisions

- **D1 (resolved)** All 8 Boutique categories in the headline; Tier A reported as a subset.
- **D2 (resolved by measurement)** Use Cloud-OpsBench categories, not the v1 six classes. Rule
  fixed beforehand: keep the v1 classes only if the mapping retains at least 70% of Tier A cases
  and every class has at least 2 held-out types (`scripts/cloudops_label_mapping.py`,
  `data/cloudops/label_mapping_d2.json`). On the Boutique scope: strict mapping keeps 268/383
  (69.97%, just under the threshold; the script's rounding shows 0.70), with 0 types for
  `container_crash` and `missing_config`. A generous mapping keeps 287/383 (74.9%) only through
  judgment-call assignments and still has 0 types for `container_crash` and one held-out type each
  for `oom_killed`, `probe_failure` and `missing_config`. Both fail the held-out rule.
- **D3 (resolved by measurement)** No gold-free single-object selector; the model identifies the
  object from a namespace-wide view. Rule fixed beforehand: adopt a selector only if recall@3 is
  about 90% or higher (`scripts/cloudops_object_selector.py`, a simple heuristic, unchanged
  between runs). Boutique Tier A: recall@3 0.751 on train (n=213) and 0.975 on validation (n=80).
  Train fails the rule: Service_Routing is 0/38 (all pods look healthy) and Admission
  `missing_service_account` is missed (the pod is never created). Validation passes only because
  its held-out draw happens to contain types the heuristic handles (Scheduling is half of it);
  the two disagree by type composition, so the decision rests on the failure modes, not on one
  number. The selector is also no longer needed for context budget, since Boutique views are small.
  This shows this heuristic fails, not that no selector could. The test split was not run. The
  earlier two-system run (train 0.694, validation 0.879) gave the same decision.
- **D4 (in scope, pending audit)** Abstention is a core project claim. Planned construction:
  evidence withholding with matched truncation/noise on answerable controls so truncation itself
  is not a label shortcut, and abstain labels only where the visible evidence is consistent with
  at least two categories (verified by a rules check over the new categories and manual
  review). Cloud-OpsBench `process-label/` milestones (M1 symptom, M2 reason, M3 configuration)
  are used to validate what is withheld, not to define views, because M1 is a different tool call
  per case (pod listing, alerts or error logs). The symptom audit was re-run on Boutique Tier A only (`scripts/cloudops_symptom_audit.py`): pod
status alone separates most categories (Pending is Scheduling; image-pull and config errors are
Startup; a missing pod is Admission). `Running` spans Runtime 33, Scheduling 8 and Routing 54, and
the READY column (0/1) already separates the Runtime ones, so the Runtime versus Routing ambiguity
pool that motivated the abstention plan largely disappears in Boutique. The earlier two-system
audit was dominated by Train-Ticket DB faults. The abstention construction therefore needs
rethinking (see the trivial-baseline finding below) and is **not yet designed**. Derived cases inherit the source root cause's split. Abstain labels are constructed, not
  observed, and must be reported as such. Not yet built.

## Measurement: draft view size (Boutique, train + validation, Tier A, n=293)

`scripts/cloudops_view_tokens.py`, Qwen3-1.7B tokenizer (snapshot
`70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`), view tokens only (excluding system prompt and chat
template). Draft view v1: `get pods`, unfiltered `get events`, alerts, `describe` for up to 5
abnormal pods (ranked: bad status 3, restarts 2), and up to 5 non-empty cached `GetErrorLogs`
summaries. Results in `data/cloudops/view_tokens_draft1.json`. Test split not measured.

Median 1,719 tokens, p90 4,083, max 53,452. Cases fitting a budget: 4,096 tokens 90.4%,
8,192 97.6%, 16,384 98.3%, 32,768 99.0%. Per-category medians: Admission 1,225, Routing 1,242,
Scheduling 1,744, Startup 1,716, Runtime 2,230.

- **Events are the outlier source.** Events exist in only some cases and an unfiltered dump can
  reach tens of thousands of tokens (max 53k, the large cases are Startup and Scheduling).
- **Events can be stale.** In `boutique/startup/1`, 42 of 53 event objects are not in the case's
  current pod list; they look like leftovers from earlier injections in the same namespace and
  can contradict the labeled fault. Checked on one case only; to be verified across cases and
  reported. Filtering (objects present in the current pod list, recency) is required.
- **Not measured:** whether the faulty pod is among the 5 described pods, and whether any view
  contains enough evidence to diagnose the case. Token size does not show view quality.
- This is a draft view; the numbers describe it, not the final input design.

Superseded two-system measurement (git `be224e8`): Train-Ticket views had medians of 14.8k to
25.1k tokens (describe of five pods about 14k), which motivated the Boutique-only scope.

## Measurement: view v2 size and evidence coverage (Boutique, train + validation, Tier A, n=293)

Size (`scripts/cloudops_view_tokens.py`, JSON form of the `PromptInput`, view only, no system prompt):
median about 5.0k tokens per case (category medians: Routing 4.1k, Scheduling 4.9k, Startup 5.0k,
Admission 5.6k, Runtime 5.6k), p90 about 8k, maximum 14.4k. Cases at or under 4,096 tokens: 7.8%;
8,192: 89.4%; 16,384: 100%. An earlier representation that repeated column headers on every table
row was about 6.6k median; removing redundant `details` cut it. Raw-text size of the earlier v1
draft (1.7k median) is not comparable because it lacked the namespace tables.

Coverage (`scripts/cloudops_view_coverage.py`): a Cloud-OpsBench milestone counts as covered when an
admissible tool use maps to a component present in the view, and its evidence patterns match that
component's own observations (not the whole view; an earlier version matched anywhere and was fixed).
Results are in `data/cloudops/view_coverage_draft3.json`.

| Category | Symptom/reason milestones | Last (root-cause configuration) milestone |
| --- | --- | --- |
| Startup | M1 100%, M2 100% | M3 9% (needs the deployment manifest) |
| Runtime | M1 100%, M2 100% | M3 0% (manifest, deployment/replicaset describe) |
| Scheduling | M1 100%, M2 100% | M3 17%, M4 0% (node describe, cluster configuration, PV/PVC) |
| Admission | M0 100%, M1 100%, M2 91% | M3 77% (resource-quota table added; all milestones 68%) |
| Service_Routing | M1 100%, M2b 79%, M2c 63%, M3 62%, M4 100% | M2 and M2a 0% (needs `GetAppYAML`) |

All-milestones coverage is 0 to 12% (Admission 68%) because the final milestone usually needs a manifest or
node/cluster detail the view does not carry. Interpretation (not yet demonstrated): for the coarse
category label the symptom and reason milestones are the relevant ones, and these are covered for
Startup, Runtime, Scheduling and Admission; Service_Routing is the weak category (service reason
evidence only partly covered, and its selector/port details depend on manifests). Fine-grained
root cause will often need manifests and is exploratory only. Whether a model can actually diagnose
from the view is untested; coverage shows evidence presence, not sufficiency.

Next candidate additions, only if justified on train and validation: `GetAppYAML` (manifests),
`describe` for services with empty endpoints, and PV/PVC tables. Each costs tokens.

## Finding: a trivial baseline scores about 97% on the coarse label (blocks the headline)

`scripts/cloudops_trivial_baseline.py` applies five rules to the view's pod and deployment tables only
(Pending means Scheduling; image-pull or config-error status means Startup; any not-Ready pod,
non-Running status or restart means Runtime; a deployment short of ready replicas with no abnormal pod
means Admission; otherwise Service_Routing). On train and validation Tier A (n=293) it reaches
**accuracy 0.976 and macro-F1 0.971**, with no events, logs or labels. Per category: Runtime 1.00,
Scheduling 1.00, Routing 1.00, Admission 0.91, Startup 0.91.

Implication: the 5-class coarse label on Boutique Tier A repeats the v1 problem (rules near-perfect
on data that is too easy), and the earlier plan to compare rules with the model on it would again be
uninformative. The coarse label cannot be the sole headline. Options, not yet decided:

- make fine-grained root cause within a category the main task (where the view's events, describes and
  manifests matter), with held-out types now an unseen-label problem and so a generative or retrieval
  formulation rather than classification;
- bring Tier B (Code defect, Performance, Infrastructure) and later Train-Ticket forward, where
  symptoms overlap (healthy-looking pods across Routing, Code, Performance), which also restores a
  real abstention pool;
- keep the coarse label as an easy tier and report it with the trivial baseline beside it.

Other open items: the view does not yet filter stale events (the `startup/1` case contained
FailedScheduling events for pods not in the case; the protocol requirement stands but is not
implemented); the quota-evidence gap was a case-specific misreading and is closed.

## Finding: scope extended to all 8 categories; baseline still high, abstention pool absent

Train and validation, Boutique, all 8 categories (n=422), `scripts/cloudops_trivial_baseline.py
--all-categories`:

- The original five pod-table rules fall to accuracy 0.678 and macro-F1 0.502, because they have no
  rule for the new categories (Code 0.00, Performance 0.00, Infrastructure 0.00).
- A natural, untuned extension (a not-Ready node means Infrastructure; alert evidence with
  network/latency/delay/packet keywords means Performance, other alerts mean Code defect) reaches
  **accuracy 0.900 and macro-F1 0.874**: Code 0.67 (27 of 82 labeled Performance), Infrastructure
  0.72 (8 of 29, kube-proxy cases, look like Routing), the five earlier categories as before.
- This is only a train/validation figure with a keyword rule fitted to nothing in particular; the
  validation Performance type (`pod_network_delay`) has "network" in its alerts, whereas the test
  Performance type (`pod_cpu_overload`) does not match that keyword rule, so the baseline is
  expected to degrade on test. Not run.
- So adding Tier B makes the coarse label harder (macro-F1 0.971 to 0.874) but not hard.

Abstention pool: counting cases whose pod, deployment and node tables all look healthy, only
Application_Code_Defect qualifies (71 of 82, every one with alerts present); all other categories
have 0 such cases. Each category has a distinct cluster-state signature in this dataset, so there is
no natural cross-category ambiguity. A model (or rule) that sees fully healthy tables can only
answer Code defect; the Running-pod Runtime/Routing overlap of the two-system data does not occur
in Boutique. Abstention would have to be constructed from evidence withholding (for example, removing
alerts and error logs from the Code cases, or withholding decisive reason evidence within a category),
with the matched-control and review safeguards in D4. The label would be a constructed property of
the withheld evidence, not an observed ambiguity.

Open consequences:

- The coarse label does not discriminate rules from models. The informative task is likely the
  fine-grained root cause within a category (for example, which of 12 scheduling causes), where
  events, describes and manifests matter. That changes held-out semantics (unseen labels) and the
  model formulation (generative or retrieval, not classification). Not decided.
- Performance training data is 8 cases from two node-level types, because both pod-level types
  (`pod_network_delay`, `pod_cpu_overload`) are held out. Training cannot see a pod-level
  performance fault before testing on one. The split rule's 8-case eligibility floor caused this;
  changing it is a split revision that must be disclosed (no model output has been seen).

## Task v2 (decision D5): definition-grounded fine-grained diagnosis

Decided after the baseline finding: the coarse category does not separate rules from models, so the
main task is the fine-grained root cause.

**Formulation.** Input: the view (observations with evidence IDs) plus a fixed **menu** of all 48
Boutique root causes with one-sentence definitions (`data/cloudops/root_cause_menu.json`, about 1,577
tokens, built by `scripts/cloudops_build_menu.py`). Output: one menu root-cause ID (or abstain),
supporting evidence IDs, explanation, recommended checks, in the v1 strict JSON discipline with
`category` derived from the menu. Held-out types (validation and test) **appear in the menu at
inference but never in training**, so the test measures diagnosis from a definition rather than
memorised examples; a supervised closed-set classifier cannot score on them by construction, which is
why the menu is part of the input.

**Menu provenance.** 40 entries are the first sentence of Cloud-OpsBench
`fault_knowledge/*.yaml` `general_description` (nine files renamed to labels by an explicit alias
table); trigger commands and injection details are never used. The eight `code_*` types have no
knowledge file, so their descriptions are **written by us from the type names** and flagged
`source: authored`. Entry quality and length vary, which can bias which types a model finds easy;
this is a limitation, and per-type results must be reported.

**Metrics.** Headline: fine-grained accuracy@1 over the held-out test types, with accuracy@3,
per-type and per-category results and coarse-category accuracy/macro-F1 beside it; clustered
confidence intervals by root cause; abstention reported separately (D4). Compared with the baselines
below, not with v1.

**Baselines (development strata of split r2: train, U-val, S-val; Boutique, n=391; no training, test not run; the numbers moved slightly from the earlier split's 0.327 and 0.874):**

| Baseline | Fine-grained accuracy@1 | Notes |
| --- | ---: | --- |
| Chance over the menu | about 0.02 | 1 of 48 |
| Lexical TF-IDF retrieval to the menu (`scripts/cloudops_retrieval_baseline.py`) | **0.294** (@3 0.414) | within the gold category 0.432; dev strata, n=391 |
| Trivial coarse rules (`scripts/cloudops_trivial_baseline.py --extended`) | coarse 0.847 / macro-F1 0.810 | coarse label only, dev strata |

Per category (retrieval, accuracy@1): Startup 1.00, Admission 0.85, Runtime 0.31, Scheduling 0.31,
Performance 0.22, Code defect 0.07, Infrastructure 0.07, Service_Routing 0.02. The retrieval baseline
is untuned and its scores depend on description wording (for example, the authored Code descriptions
are weak lexical targets), so it is a floor, not a ceiling. The task is non-trivial for lexical
methods while the coarse label is not.

**Abstention (D4, revised).** Defined within a category: withhold decisive reason evidence so that
sibling root causes cannot be told apart; the model should still name the category and hedge between
siblings. Matched truncation/noise on answerable controls, verified ambiguity (siblings consistent with
the visible evidence by a retrieval/rules check plus manual review), and inheritance of the source
root-cause's split remain as before. Not yet built.

**Open items.**

- **D6 (resolved)** Seen-type, unseen-target stratum S added (see Split rule).
- **D7 (resolved)** Split revised (r2): sibling rule, train-share floor, Performance now keeps `pod_network_delay` in train.
- The evidence-availability audit for Code defect and Performance (alerts only, no metrics or source).
- Prompt length: view about 5k tokens plus menu 1.6k, about 7k before system instructions; training and
  inference cost on the 1.7B model is untested, and the Phase 1 context-selection results (which found
  no overall gain) apply.
- Training formulation (supervised LoRA with the menu in the prompt) and its leakage checks are not
  designed.
