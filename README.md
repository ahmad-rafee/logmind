# LogMind

LogMind is a read-only Kubernetes incident diagnosis project for the MSGAI course, motivated by ZadAlkhier operations. **Phase 0 is complete:** frozen synthetic data, CPU rules, a pinned local instruction-model baseline, strict prediction artifacts, held-out evaluation, reviewed factual support, and repeated cold/warm latency/memory benchmarks. On 50 held-out synthetic cases, rules achieved 100% accuracy and Qwen3-1.7B 50%. See the [Phase 0 report](experiments/PHASE0_REPORT.md) for results, evidence, and limitations.

**Phase 2 is complete:** the selected epoch-2 LoRA reached 82% category accuracy
on the same previously visible synthetic test, with weaker output validity and
slower inference than the base model. See the [final report](experiments/PHASE2_FINAL_REPORT.md)
and [presentation](presentation/README.md). The workbench now includes this
adapter and an opt-in read-only live cluster showcase; live results are unscored.

Read [Algorithm and code flow](CODE_FLOW.md) for the diagnosis logic, module responsibilities, and end-to-end execution path.
For a plain-language tour with examples and a glossary, read the [system walkthrough](docs/SYSTEM_WALKTHROUGH.md).

**Phase pre-1 is complete:** the optional local web workbench provides a workspace
overview and an incident browser with verified frozen-data filters, JSON/JSONL
import, grouped evidence, a separate evaluation-label view, and a diagnosis workspace
with independent rules/model runs, cancellation, citations, and saved-run exports.
**Compare** opens verified Phase 0 metrics and matching outputs; **Review** creates
editable rating worksheets and validated exports from the unchanged preregistered
samples. See [web UI architecture and usage](docs/WEB_UI.md) for the walkthrough
and [verification and handoff](docs/WEB_UI_HANDOFF.md) for acceptance evidence,
supported scope, and repeatable browser checks.

```bash
make web-setup
make web
# Open http://127.0.0.1:8000; stop with Ctrl-C
```

The UI and rules run on CPU without the model extra. Use `make web-model` to start
with both web and GPU model extras; cache the pinned weights first with
`make download-model`. The model is loaded only when explicitly selected.
Open **Incidents** to browse validation data by default. Import approved, redacted
`Incident` or evidence-only `PromptInput` objects through file upload or paste;
imports are limited to 1 MiB / 200 records and are not saved to the dataset.
Choose a case and run a baseline in **Diagnosis workspace**. Runs are saved under
`experiments/runs/web/`; **Saved runs** restores their exact evidence and exports.
Comparison/review works on CPU without model weights. The published archive is
read-only; new worksheets and exports are saved under `experiments/runs/reviews/`.

**Phase 1 is complete.** The [final report](experiments/PHASE1_REPORT.md) covers
prompt formatting, context selection, locked test confirmation and repeated
cold/warm benchmarks. The selected original-JSON candidate saved **34.75% of test
input tokens** and retained all **174 gold excerpts**, but accuracy was **46% versus
50%** for full input. Median latency was similar and candidate p95 was worse;
no overall improvement is established. Both fresh single-agent reviews flagged
8/14 sampled outputs, with interpretation limits and prior test visibility disclosed.

The progression and raw evidence remain available: [format comparison](experiments/PHASE1_FORMAT_REPORT.md),
[conservative v1 selector](experiments/PHASE1_CONTEXT_REPORT.md),
[v2 input audit](experiments/PHASE1_CONTEXT_V2_REPORT.md), and
[matched validation/review](experiments/PHASE1_CONTEXT_V2_VALIDATION_REPORT.md).
The [final protocol](experiments/PHASE1_FINAL_PROTOCOL.md) and committed lock fix
the reference/candidate and eight-case category-plus-long-context benchmark.
Development commands still reject test inference; final confirmation requires
the explicit locked command. The existing UI retains its Phase 0 configuration.

```bash
make phase1-final-run PHASE1_FINAL_RUN_DIR=experiments/runs/my-phase1-final
```

Use a fresh output path. After source/dependency changes, use a writable copy of
the final archive's captured reproduction bundle, which matches the lock.

**Phase 2 is complete.** The locked epoch-2 LoRA adapter achieved **82% test
accuracy (41/50)** versus **50% (25/50)** for the fresh base, with six-class macro-F1
**0.4821 → 0.8839**. The tradeoffs matter: validity fell **45/50 → 44/50**, the
single-agent stratified review flagged **8/14 outputs in both arms**, both ambiguity
abstentions failed, and observed unmerged-adapter inference was slower. See the
[final report](experiments/PHASE2_FINAL_REPORT.md) for complete results and limits.

The [12-slide presentation](presentation/README.md) includes
[PowerPoint](presentation/logmind-phase2.pptx), [PDF](presentation/logmind-phase2.pdf)
and [speaker notes](presentation/speaker-notes.md), covering the original study,
abstention-v2 results, and a [short demo with fallback](presentation/DEMO.md).
The [final archive](experiments/reports/phase2-final-v1/)
retains raw outputs, reviews, benchmark strata and CPU-verified reproduction inputs.
The warm-order amendment was documented before test; prior test visibility,
correlated synthetic variants and single-agent judgment remain explicit.

Training used three fixed epochs / 39 updates, with epoch 2 selected only on
validation. The [training report](experiments/PHASE2_TRAINING_REPORT.md),
[scientific protocol](experiments/PHASE2_TRAINING_PROTOCOL.md) and
[final lock](experiments/configs/phase2-final-v1.json) preserve those decisions.
No context filtering, quantization or test-based retuning was combined with LoRA.
Phase 3 quantization/combined-system experiments remain future work.

Adapter tensors remain locally in `experiments/runs/phase2-lora-v1/checkpoints/`
and the selected copy in `experiments/runs/phase2-final-v1/adapter/`. Exact paths,
sizes and hashes are recorded in the archives; tensor/base weights are not bundled
in Git. Historical training/Phase 1 locks require their captured source checkout
because later final-runner additions changed the working source inventory. Use
fresh output directories for reproduction, and never execute/install inside a
published archive. The web UI retains its original Phase 0 configuration.

## Setup and commands

Install [uv](https://docs.astral.sh/uv/) and GNU Make, then run these commands from the project root:

```bash
make setup
make check
make validate
make cli
```

Python 3.12.13 is selected by `.python-version`; exact dependencies are pinned in `uv.lock`. Setup and Python execution targets use `--locked` to reject stale lockfiles. `make setup` runs `uv sync --locked`, including development dependencies. `make build` runs `uv build`, which resolves its isolated build dependencies from `[build-system]` separately from the runtime lockfile. A core-only installation uses `uv sync --locked --no-dev`. Without Make, run the underlying `uv` commands shown in [Makefile](Makefile). `uv run --locked python -m logmind` also exposes the CLI.

### Makefile reference

Run `make` or `make help` for the command list. Checks return a nonzero exit code on failure.

| Target | Purpose |
| --- | --- |
| `make setup` | Install locked runtime and development dependencies. |
| `make check` | Run lint, formatting verification, and all tests. |
| `make test` | Run pytest. |
| `make lint` | Run Ruff lint checks. |
| `make format` | Apply Ruff formatting to source and tests. |
| `make format-check` | Check formatting without modifying files. |
| `make build` | Build wheel and source distribution in `dist/`. |
| `make schemas` | Export seven JSON Schema contracts, including candidate/frozen manifests, to `schemas/`. |
| `make generate` | Generate the 150-record candidate dataset and manifest using seed 42. |
| `make freeze` | Audit the candidate and create a frozen version with reproduction inputs. |
| `make verify-dataset` | Verify the frozen data, split membership, provenance, and checksums. |
| `make rules` | Run rules on frozen validation data and save predictions, raw records, metrics, and review sample. |
| `make evaluate` | Recompute metrics from the run's authoritative records.jsonl. |
| `make training-setup` | Install locked CUDA model and PEFT training dependencies. |
| `make training-execution-lock` | Create a new source/runtime lock at TRAINING_EXECUTION_LOCK; refuses replacement. |
| `make training-execution-verify` | Check execution sources, scientific plan and installed runtime without loading weights. |
| `make training-run` | Run the locked train/validation experiment in a fresh TRAINING_RUN_DIR; no test inference. |
| `make training-plan-lock` | Create a scientific plan at TRAINING_PLAN; refuses replacement. |
| `make training-plan-verify` | Verify scientific settings, preparation sources and data/review pins. |
| `make training-target-audit` | Audit v2 train targets on CPU; override TRAINING_TARGET_AUDIT_DIR for a fresh run. |
| `make training-memory-pilot` | Run disposable train-only LoRA steps; override TRAINING_PILOT_DIR for a new run. |
| `make model-setup` | Install the pinned optional CUDA model runtime. |
| `make download-model` | Download immutable model/tokenizer revisions into the local cache. |
| `make model` | Run the fixed zero-shot model on frozen test data; override MODEL_RUN_DIR for reruns. |
| `make phase0-benchmark` | Repeat matched cold/warm measurements for both backends; override BENCHMARK_DIR for reruns. |
| `make validate` | Validate the example incident fixture or the supplied `INCIDENTS` file. |
| `make validate-predictions` | Validate `PREDICTIONS` against `INCIDENTS`. |
| `make cli` | Show CLI commands and usage. |
| `make web-setup` | Install the optional web runtime and API test dependencies. |
| `make web` | Start the loopback-only web workbench; override WEB_PORT if needed. |
| `make web-model` | Start the workbench retaining both web and pinned CUDA model extras. |
| `make web-check` | Run lint, formatting, and all tests including optional web API tests. |
| `make web-browser-setup` | Install optional Playwright tooling and matching Chromium; WEB_MODEL=1 retains model packages. |
| `make web-browser-check` | Run isolated browser acceptance; WEB_MODEL=1 adds real GPU inference/cancellation. |
| `make phase1-audit` | Verify full information/evidence retention in both prompt representations on CPU. |
| `make phase1-run` | Run the fixed two-arm formatting experiment on the full validation split. |
| `make context-audit` | Audit full/selected inputs, original-gold retention and selection decisions on validation. |
| `make context-smoke` | Run the augmented train GPU integration probe; no quality metrics. |
| `make context-run` | Run four full/selected validation arms with the fixed context policy. |
| `make context-v2-audit` | Audit v2 note filtering and original-gold retention on validation. |
| `make context-v2-tokens` | Count real cached-tokenizer inputs in a prepared v2 audit on CPU. |
| `make context-v2-run` | Run the four-arm v2 validation comparison on the pinned model. |
| `make phase1-final-lock` | Create a new final source/candidate/benchmark lock on CPU; never replaces an existing lock. |
| `make phase1-final-run` | Run locked test confirmation and paired repeated cold/warm benchmarks in a new directory. |

Override `INCIDENTS`, `PREDICTIONS`, and `SCHEMA_DIR` with paths appropriate to your run; `UV` overrides the uv executable. `PREDICTIONS` has no default, so its validation target requires a path. These commands operate on paths relative to the project root. For example:

```bash
make validate INCIDENTS=data/generated/incidents.jsonl
make schemas SCHEMA_DIR=dist/schemas
```

To check a prediction JSONL file against an incident dataset:

```bash
make validate-predictions PREDICTIONS=predictions.jsonl INCIDENTS=incidents.jsonl
```

Validation rejects extra fields, incorrect types, blank records, duplicate IDs, invalid evidence references, and scenario IDs shared across splits. Prediction validation reports coverage and permits a subset of incidents; it does not calculate metrics or require complete evaluation coverage. Commands exit nonzero on validation failure.

### Seeded data generation

```bash
make generate
make validate INCIDENTS=data/generated/v1-seed42/incidents.jsonl
make generate SEED=43 DATA_DIR=data/generated/v1-seed43
# Equivalent CLI:
uv run --locked logmind generate --seed 42 --output data/generated/v1-seed42
```

`SEED` defaults to 42; `DATA_DIR` defaults to `data/generated/v1-seed$(SEED)` and `TEMPLATES` to `data/scenarios/templates`. The CLI also derives its default output directory from the chosen seed. Run commands from the repository root so the default template path resolves. A packaged installation needs a local checkout of the template files or an explicit `--templates` path.

The generator requires all 42 baseline files with their reviewed scenario/category/split assignments. It produces `incidents.jsonl` (150 records), `train.jsonl`, `validation.jsonl`, and `test.jsonl` (50 each), plus a strict `manifest.json` with the seed, generator/source and template hashes, file SHA-256 checksums, and separate record/scenario counts. Outputs are **candidates, not a frozen test set**. Identical reruns are accepted without changing files; different contents at the output path cause an error instead of an overwrite.

Answerable scenarios produce baseline, wording, noisy, and long variants. Wording changes only allowlisted snapshot framing; reason codes, raw events/logs, structured facts, names, timestamps, and numerical evidence stay intact. Gold excerpts follow those wording changes and are revalidated. Noisy variants add 2–4 benign supplied workload notes; long variants add 32. Original observations are retained, with seeded ordering to vary evidence position. These are metadata notes, not invented application logs for containers that never started. The six abstention scenarios remain baseline-only with their information gaps preserved.

Reproducibility uses local per-scenario random generators, stable input/output ordering, and opaque seed-derived incident IDs. Reuse Python 3.12, `uv.lock`, identical template bytes, and the recorded generator source for matching artifacts. These conservative variants have limited linguistic diversity and are not new independent causal scenarios. See [candidate dataset notes](data/generated/README.md).

### Frozen dataset v1

Use `data/frozen/v1/train.jsonl` for training/rule development, `validation.jsonl` for selection, and `test.jsonl` only for held-out evaluation. Each contains 50 records across 14 scenarios; combined there are 150 records across 42 scenarios. Phase 0 held-out results are already published; Phase 1 development uses train/validation and discloses that prior test visibility. Do not tune rules, prompts, or thresholds on test labels or outputs.

```bash
make verify-dataset
# Creation audits the candidate before freezing; identical existing v1 is reused:
make freeze
# Equivalent verification CLI:
uv run --locked logmind verify-dataset data/frozen/v1
```

`DATA_DIR` selects the candidate; `FROZEN_DIR` defaults to `data/frozen/v1` and `DATASET_VERSION` to `v1`. A differing existing release is never overwritten. Frozen JSONL bytes match the candidate, whose manifest is preserved as `candidate-manifest.json`. The frozen manifest records audit checks, seed/counts/checksums, runtime versions, and hashes of every reproduction artifact. Verification checks the recorded manifest hash; `--expected-sha256` accepts an additional externally recorded pin. Checksums detect changes relative to that pin; they are not digital signatures or filesystem write protection.

The `reproduction/` bundle preserves baseline JSONL files, Python source, package metadata, Python version selection, `uv.lock`, README, and Makefile. Copy it to a writable temporary directory before running it so installation/bytecode files do not alter the sealed artifact inventory. See [frozen dataset instructions](data/frozen/README.md) for regeneration and the manifest pin. Ruff excludes `data/frozen` to avoid rewriting captured source during formatting. Later dataset changes require a new version and checksums.

### Rules baseline and evaluation

```bash
make rules
make evaluate
# Change the directory for additional runs; prior artifacts are preserved:
make rules RUN_DIR=experiments/runs/another-validation-run
```

The default is frozen validation (`RULE_SPLIT=validation`); train can be selected with `RULE_SPLIT=train`. Output defaults to `experiments/runs/rules-v1-$(RULE_SPLIT)` and existing runs are not overwritten. `make evaluate` writes a separate `metrics-recomputed.json`; override `EVALUATION_REPORT` for additional evaluations. Held-out test evaluation requires an explicit test split selection and should happen only once rules/settings are fixed.

Rules consume only observations and use explicit event/termination evidence, matched application-error exits, and supplied target selection; missing or conflicting evidence produces insufficient_evidence. Run metadata pins the rules source by SHA-256 and records the exact frozen split checksum. All recommended checks are read-only. Authoritative `records.jsonl` retains raw responses, strict parse/schema/reference errors, and per-incident timing. The valid-only `predictions.jsonl` is a convenience export, not the evaluation denominator.

Metrics include full-N accuracy, answerable accuracy, six-class macro-F1, class support/confusion matrix, parse/schema/reference validity, and abstention behavior by ambiguity group. Invalid/missing outputs count as incorrect. The metrics use explicit standard-library formulas without adding GPU or scientific-library dependencies to the CPU core. Automatic flags identify a narrow subset of unknown references, named resources, and numeric contradictions; reviewed_hallucination_rate remains null until the review worksheet is completed.

The first [validation report](experiments/reports/rules-v1-validation.json) has N=50 across 14 scenarios, accuracy=1.0, macro-F1=1.0, and valid-output rate=1.0. The completed [held-out comparison](experiments/PHASE0_REPORT.md) reports rules accuracy/macro-F1=1.0/1.0 and model=0.5/0.4821, with 90% model validity and no runtime errors. Single-agent review found unsupported factual claims in 0/14 rules and 9/14 model sampled outputs; this is not independent human review or a production rate. Raw evidence, metrics, and environment/configuration metadata are archived. See [reproduction commands](experiments/PHASE0_REPRODUCE.md) and the [review rubric](experiments/REVIEW_PROTOCOL.md).

### Local model and benchmarks

```bash
make model-setup
make download-model
make model MODEL_RUN_DIR=experiments/runs/reproduced-model-test
make phase0-benchmark BENCHMARK_DIR=experiments/runs/reproduced-benchmark
```

The fixed configuration is `experiments/configs/qwen3-1.7b-zero-shot-v1.json`: Qwen3-1.7B and tokenizer commit 70d244cc86ccca08cf5af4e1e306ecf908b1ad5e, BF16 CUDA/SDPA, four CPU threads, seed 42, greedy generation, thinking disabled, 512 output-token cap, no repair/truncation. PyTorch 2.7.1+cu128 and Transformers 4.57.6 are pinned in the optional model extra and uv.lock. Core CPU setup does not install them. Inference uses cached immutable files without remote code execution; weights are not stored in the repository.

Benchmarks use seven score-independent hash-selected inputs, three repetitions, fresh processes for each cold measurement, and an explicit discarded warm-up before warmed repetitions. Model warm median/p95 latency was 10.14/12.78 seconds; rules 0.29/0.38 milliseconds. The subset contains no long variant; the report separately records full-test token/memory maxima and shared-GPU limitations. Review summaries can be recomputed with `logmind review-summary SAMPLE COMPLETED --output NEW_JSON`; it validates sample completeness and unchanged original facts/outputs.

## Stack and hardware

The core uses Python 3.12, Typer, and Pydantic v2; development checks use pytest and Ruff. The optional model runtime uses pinned PyTorch/Transformers, with psutil for RSS measurements. Exact model/tokenizer revisions, prompt/source hashes, dependencies, and benchmark settings are retained in the [Phase 0 evidence archive](experiments/reports/phase0/).

Inspection on 2026-11-12 found WSL2, an Intel i9-13900H (8 logical CPUs exposed), 31 GiB RAM, and an NVIDIA RTX 5060 Laptop GPU with 8 GB VRAM. CUDA BF16 execution, model fit, and repeated inference are verified; the full model test peaked at 3.859 GiB allocated / 4.148 GiB reserved GPU memory. The package uses uv-managed Python 3.12.13 rather than system Python 3.10.12. Benchmarks ran on the shared laptop GPU; no live cluster is needed.

## Six incident labels

1. container_crash: unsuccessful application/process exit, including failed migration Jobs; repeated restarts are not required;
2. oom_killed: container terminated after exceeding memory;
3. image_pull_failure: invalid image, missing registry access, or pull authentication;
4. probe_failure: failing readiness or liveness probe;
5. missing_config: missing ConfigMap or Secret;
6. scheduling_failure: insufficient resources or unsatisfied placement constraints.

Classify the primary cause, not just a secondary status. Allow insufficient_evidence when inputs do not justify a firm cause.

## First implementation milestone

Build a command-line, reproducible baseline before training. A deterministic rules baseline will check the data and evaluation pipeline. Then an unmodified small instruction model will produce JSON using a fixed zero-shot prompt. These are separate baselines; rules are not presented as a language model. Both run on the same frozen held-out incidents.

The implementation should create a versioned synthetic/controlled dataset, schema validation, JSONL prediction files, root-cause accuracy and macro-F1, hallucination review, and latency/memory measurements. The proposal suggests a Qwen instruction model around 1.5B-3B parameters, but the exact model and runtime should be chosen after hardware inspection and pinned by revision.

## Package layout

    logmind/
      README.md
      DATA_AND_EVALUATION.md
      ROADMAP.md
      pyproject.toml
      Makefile
      uv.lock
      .python-version
      src/logmind/
        __init__.py
        __main__.py
        cli.py
        schemas.py
        jsonl.py
        generation.py
        freezing.py
        rules.py
        evaluation.py
        pipeline.py
      tests/
        fixtures/incident.jsonl
        test_schemas.py
        test_jsonl.py
        test_cli.py
        test_generation.py
        test_freezing.py
        test_rules.py
        test_evaluation.py
        test_pipeline.py
        test_templates.py

`schemas.py` defines incidents, prompt-visible inputs, predictions, run manifests, and prediction envelopes that retain invalid raw outputs. `Incident.to_prompt_input()` explicitly selects only incident ID and observations. Future prompt builders must consume this input type. Observation text/details must contain only information available at diagnosis time.

The [scenario catalogue](data/scenarios/README.md) and [template reviews](data/scenarios/templates/README.md) cover all 42 fictional baselines. The [frozen v1 manifest](data/frozen/v1/manifest.json) and candidate bytes remain unchanged. Tests cover data integrity/generation, rules, metrics, model prompt/config boundaries, invalid-output preservation, review validation, and archived evidence. Phase 1 context/prompt experiments and Phase 2 LoRA evaluation are complete; Phase 3 quantization remains future work. Published results remain fixed.

## Boundaries

The tool should never change a cluster or execute repairs. Use fictional names and credentials in synthetic records. Real workplace logs require approval and redaction before use. Synthetic-data scores will not establish production reliability.

For the trained epoch-2 adapter in the workbench, start
`uv run --locked --extra web --extra model --extra training logmind-web`, then
select **LoRA v2 · structured JSON · abstention trained** in the diagnosis workspace. The selected local
adapter artifacts must be present. See [the web guide](docs/WEB_UI.md).

A live cluster showcase is also available with explicit read-only collection:
`make web-showcase KUBE_CONFIG=/path/to/config KUBE_CONTEXT=context`.
Open **Incidents → Live Kubernetes**, select a pod/container, preview its evidence,
then run a diagnosis. Logs are opt-in; snapshots are unscored. See the
[collection limits and demo instructions](docs/WEB_UI.md#live-kubernetes-showcase).

Showcase diagnoses also receive a separate application evidence check. Unsupported
claims display **Diagnosis not supported** while retaining the model's proposal.
A passing minimum category check does not validate every factual claim. New runs
export `assessments.jsonl`; structurally valid prediction exports remain unscreened.

A separate [abstention v2 candidate](data/abstention/README.md) now prepares healthy,
recovered, unrelated-target, and ambiguous snapshots alongside genuine failures.
It contains 50 train and 36 validation/test records per split, with train-only
supervision and an offline token audit. See the [data review report](experiments/ABSTENTION_V2_DATA_REPORT.md).
V2 training and matched confirmation are complete; v1 data and results stay fixed.
See the [v2 results and limitations](experiments/ABSTENTION_V2_REPORT.md): 35/36
correct categories versus 18/36 for the original adapter on the new synthetic set,
with 17/18 genuine failures and 18/18 correct abstentions. This is 12 related
scenario groups, not an independent production evaluation.

The current showcase defaults to **LoRA v2 · structured JSON · abstention trained**.
It correctly abstained on the saved staging snapshot that the original adapter
misdiagnosed. Original/raw backends remain selectable; interactive snapshots are
unscored and the separate application evidence check remains active.
