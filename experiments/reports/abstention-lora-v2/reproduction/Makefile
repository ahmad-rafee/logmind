# Developer commands. Run `make help` to list targets.
# Override paths/tools on the command line, e.g.:
#   make validate INCIDENTS=data/generated/incidents.jsonl
#   make validate-predictions PREDICTIONS=predictions.jsonl INCIDENTS=incidents.jsonl
UV ?= uv
INCIDENTS ?= tests/fixtures/incident.jsonl
PREDICTIONS ?=
SCHEMA_DIR ?= schemas
SEED ?= 42
DATA_DIR ?= data/generated/v1-seed$(SEED)
TEMPLATES ?= data/scenarios/templates
FROZEN_DIR ?= data/frozen/v1
DATASET_VERSION ?= v1
RULE_SPLIT ?= validation
RUN_DIR ?= experiments/runs/rules-v1-$(RULE_SPLIT)
EVALUATION_REPORT ?= $(RUN_DIR)/metrics-recomputed.json
MODEL_CONFIG ?= experiments/configs/qwen3-1.7b-zero-shot-v1.json
MODEL_RUN_DIR ?= experiments/runs/qwen3-1.7b-v1-test
BENCHMARK_DIR ?= experiments/runs/phase0-benchmark
WEB_PORT ?= 8000
WEB_MODEL ?= 0
BROWSER_EXECUTABLE ?=
PHASE1_CONFIG ?= experiments/configs/phase1-format-v1.json
PHASE1_AUDIT_DIR ?= experiments/runs/phase1-format-v1-audit
PHASE1_RUN_DIR ?= experiments/runs/phase1-format-v1-validation
CONTEXT_CONFIG ?= experiments/configs/phase1-context-v1.json
CONTEXT_AUDIT_DIR ?= experiments/runs/phase1-context-v1-validation-audit
CONTEXT_RUN_DIR ?= experiments/runs/phase1-context-v1-validation
CONTEXT_PROBE_DIR ?= experiments/runs/phase1-context-v1-probe
CONTEXT_V2_CONFIG ?= experiments/configs/phase1-context-v2.json
CONTEXT_V2_AUDIT_DIR ?= experiments/runs/phase1-context-v2-validation-audit
CONTEXT_V2_RUN_DIR ?= experiments/runs/phase1-context-v2-validation
PHASE1_FINAL_LOCK ?= experiments/configs/phase1-final-v1.json
PHASE1_FINAL_RUN_DIR ?= experiments/runs/phase1-final-v1
TRAINING_PILOT_DIR ?= experiments/runs/phase2-lora-memory-v1
TRAINING_TARGET_AUDIT_DIR ?= experiments/runs/phase2-targets-v2
TRAINING_PLAN ?= experiments/configs/phase2-lora-v1.json
TRAINING_EXECUTION_LOCK ?= experiments/configs/phase2-lora-execution-v1.json
TRAINING_RUN_DIR ?= experiments/runs/phase2-lora-v1
PHASE2_FINAL_LOCK ?= experiments/configs/phase2-final-v1.json
PHASE2_FINAL_DIR ?= experiments/runs/phase2-final-v1

.DEFAULT_GOAL := help
.PHONY: phase2-final-lock phase2-final-run

phase2-final-lock: ## Lock selected adapter and final sources before new test inference
	$(UV) run --locked --extra model --extra training logmind phase2-final-lock --output "$(PHASE2_FINAL_LOCK)"

phase2-final-run: ## Run locked base/adapter final quality and repeated cold/warm benchmarks
	$(UV) run --locked --extra model --extra training logmind phase2-final-run --lock "$(PHASE2_FINAL_LOCK)" --output "$(PHASE2_FINAL_DIR)"
.PHONY: training-setup training-memory-pilot
.PHONY: training-target-audit
.PHONY: training-plan-lock training-plan-verify
.PHONY: training-execution-lock training-execution-verify training-run

training-execution-lock: ## Pin all execution sources and installed runtime; refuses replacement
	$(UV) run --locked --extra model --extra training logmind training-execution-lock --output "$(TRAINING_EXECUTION_LOCK)"

training-execution-verify: ## Verify executable, scientific-plan and runtime pins without training
	$(UV) run --locked --extra model --extra training logmind training-execution-verify --lock "$(TRAINING_EXECUTION_LOCK)"

# This launches the full 39-update / 200-validation-prediction experiment.
# It has no test-inference mode and never resumes or replaces a prior run.
training-run: ## Run the locked 3-epoch experiment in a fresh TRAINING_RUN_DIR
	$(UV) run --locked --extra model --extra training logmind training-run --lock "$(TRAINING_EXECUTION_LOCK)" --output "$(TRAINING_RUN_DIR)"

# A scientific plan fixes choices before the full-training runner is implemented.
# Its execution-source snapshot is a separate required gate before gradients.
training-plan-lock: ## Create a new fixed training/selection/evaluation plan; refuses replacement
	$(UV) run --locked logmind training-plan-lock --output "$(TRAINING_PLAN)"

training-plan-verify: ## Verify the fixed plan, preparation code and approved target/data pins
	$(UV) run --locked logmind training-plan-verify --plan "$(TRAINING_PLAN)"

training-target-audit: ## Audit full train JSON targets without truncation or generation changes
	$(UV) run --locked --extra model logmind training-target-audit --output "$(TRAINING_TARGET_AUDIT_DIR)"

# Training is optional; the base installation remains usable without Torch/PEFT.
training-setup: ## Install the locked CUDA runtime and PEFT for adapter training
	$(UV) sync --locked --extra model --extra training

# Fresh subprocess; fails rather than reusing output or truncating a sequence.
training-memory-pilot: ## Measure disposable train-only LoRA steps in TRAINING_PILOT_DIR
	$(UV) run --locked --extra model --extra training logmind training-memory-pilot --output "$(TRAINING_PILOT_DIR)"

.PHONY: help setup test lint format format-check check build schemas validate validate-predictions cli generate freeze verify-dataset rules evaluate model-setup download-model model phase0-benchmark web-setup web web-model web-check web-browser-setup web-browser-check phase1-audit phase1-run context-audit context-run context-smoke context-v2-audit context-v2-tokens context-v2-run phase1-final-lock phase1-final-run

help: ## List available commands
	@awk 'BEGIN {FS = ":.*## "; print "Usage: make <target> [VARIABLE=value]\n"} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-23s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Install locked dependencies, including development tools
	$(UV) sync --locked

test: ## Run the test suite
	$(UV) run --locked pytest

lint: ## Check code with Ruff
	$(UV) run --locked ruff check .

format: ## Apply Ruff formatting
	$(UV) run --locked ruff format .

format-check: ## Check formatting without modifying files
	$(UV) run --locked ruff format --check .

check: lint format-check test ## Run all code checks and tests

build: ## Build wheel and source distribution in dist/
	$(UV) build

schemas: ## Export JSON schemas to SCHEMA_DIR (default: schemas)
	$(UV) run --locked logmind export-schemas "$(SCHEMA_DIR)"

validate: ## Validate INCIDENTS (default: the example fixture)
	$(UV) run --locked logmind validate-incidents "$(INCIDENTS)"

validate-predictions: ## Validate PREDICTIONS against INCIDENTS; set both paths for your data
	@test -n "$(PREDICTIONS)" || { echo 'Set PREDICTIONS, e.g. make validate-predictions PREDICTIONS=predictions.jsonl INCIDENTS=incidents.jsonl' >&2; exit 1; }
	$(UV) run --locked logmind validate-predictions "$(PREDICTIONS)" "$(INCIDENTS)"

cli: ## Show the LogMind CLI help
	$(UV) run --locked logmind --help

generate: ## Generate 150 candidate records in DATA_DIR using SEED and TEMPLATES
	$(UV) run --locked logmind generate --output "$(DATA_DIR)" --seed "$(SEED)" --templates "$(TEMPLATES)"

freeze: ## Audit DATA_DIR and create FROZEN_DIR with pinned reproduction inputs
	$(UV) run --locked logmind freeze --candidate "$(DATA_DIR)" --output "$(FROZEN_DIR)" --templates "$(TEMPLATES)" --dataset-version "$(DATASET_VERSION)"

verify-dataset: ## Verify FROZEN_DIR data, provenance, and checksums
	$(UV) run --locked logmind verify-dataset "$(FROZEN_DIR)"

rules: ## Run CPU rules on RULE_SPLIT (default validation), saving artifacts in RUN_DIR
	$(UV) run --locked logmind predict-rules --dataset "$(FROZEN_DIR)" --split "$(RULE_SPLIT)" --output "$(RUN_DIR)"

evaluate: ## Recompute metrics from RUN_DIR/records.jsonl into EVALUATION_REPORT
	$(UV) run --locked logmind evaluate "$(FROZEN_DIR)/$(RULE_SPLIT).jsonl" "$(RUN_DIR)/records.jsonl" --output "$(EVALUATION_REPORT)"

model-setup: ## Install exact CUDA model runtime alongside CPU tooling
	$(UV) sync --locked --extra model

download-model: ## Cache exact public model/tokenizer commits from MODEL_CONFIG
	$(UV) run --locked --extra model logmind download-model --config "$(MODEL_CONFIG)"

model: ## Run fixed zero-shot inference on frozen test into MODEL_RUN_DIR
	$(UV) run --locked --extra model logmind predict-model --dataset "$(FROZEN_DIR)" --config "$(MODEL_CONFIG)" --split test --output "$(MODEL_RUN_DIR)"

phase0-benchmark: ## Benchmark both backends on seven fixed inputs, three cold/warm repetitions
	$(UV) run --locked --extra model logmind benchmark --dataset "$(FROZEN_DIR)" --config "$(MODEL_CONFIG)" --output "$(BENCHMARK_DIR)" --repetitions 3

# The UI is an optional extra. Its default server binds only to 127.0.0.1.
# To retain the CUDA runtime, use uv sync/run with both --extra web --extra model.
web-setup: ## Install the optional CPU web runtime and web test dependencies
	$(UV) sync --locked --extra web --group web-test

web: ## Start the local workspace at http://127.0.0.1:8000; override WEB_PORT
	$(UV) run --locked --extra web logmind-web --port "$(WEB_PORT)"

web-model: ## Start the workspace with both web and pinned CUDA model extras retained
	$(UV) run --locked --extra web --extra model logmind-web --port "$(WEB_PORT)"

web-check: ## Run all checks, including optional web API tests
	$(UV) run --locked --extra web --group web-test ruff check .
	$(UV) run --locked --extra web --group web-test ruff format --check .
	$(UV) run --locked --extra web --group web-test pytest

web-browser-setup: ## Install the optional browser tooling and its matching Chromium binary
	$(UV) run --locked --extra web --group browser-test $(if $(filter 1,$(WEB_MODEL)),--extra model,) playwright install chromium

# Starts/stops its own loopback servers against disposable data copies; no existing server needed.
# WEB_MODEL=1 retains model packages and adds actual CUDA inference/cancellation checks.
# BROWSER_EXECUTABLE can select an already installed Chromium instead of downloading one.
web-browser-check: ## Run isolated browser acceptance; WEB_MODEL=1 adds GPU checks
	$(UV) run --locked --extra web --group web-test --group browser-test $(if $(filter 1,$(WEB_MODEL)),--extra model,) python scripts/check_web_ui.py $(if $(filter 1,$(WEB_MODEL)),--model,) $(if $(BROWSER_EXECUTABLE),--browser-executable "$(BROWSER_EXECUTABLE)",)

phase1-audit: ## Audit both full-information prompt views on validation; CPU-only, no inference
	$(UV) run --locked logmind phase1-audit --dataset "$(FROZEN_DIR)" --experiment "$(PHASE1_CONFIG)" --model-config "$(MODEL_CONFIG)" --output "$(PHASE1_AUDIT_DIR)"

phase1-run: ## Compare both prompt presentations on all 50 validation inputs using pinned GPU runtime
	$(UV) run --locked --extra model logmind phase1-run --dataset "$(FROZEN_DIR)" --experiment "$(PHASE1_CONFIG)" --model-config "$(MODEL_CONFIG)" --output "$(PHASE1_RUN_DIR)"

context-audit: ## Audit full/selected inputs in both formats on validation; CPU-only
	$(UV) run --locked logmind phase1-audit --dataset "$(FROZEN_DIR)" --experiment "$(CONTEXT_CONFIG)" --model-config "$(MODEL_CONFIG)" --output "$(CONTEXT_AUDIT_DIR)"

context-run: ## Run four full/selected validation arms; requires cached GPU model and fresh output
	$(UV) run --locked --extra model logmind phase1-run --dataset "$(FROZEN_DIR)" --experiment "$(CONTEXT_CONFIG)" --model-config "$(MODEL_CONFIG)" --output "$(CONTEXT_RUN_DIR)"

context-smoke: ## Verify actual selection/token reduction on an augmented train probe; no quality metrics
	$(UV) run --locked --extra model python scripts/check_context_selection.py --output "$(CONTEXT_PROBE_DIR)"

context-v2-audit: ## Audit narrow workload-note filtering and gold retention on validation; CPU-only
	$(UV) run --locked logmind phase1-audit --dataset "$(FROZEN_DIR)" --experiment "$(CONTEXT_V2_CONFIG)" --model-config "$(MODEL_CONFIG)" --output "$(CONTEXT_V2_AUDIT_DIR)"

context-v2-tokens: ## Count cached-tokenizer inputs in a prepared v2 audit; CPU, no weights/inference
	$(UV) run --locked --extra model logmind phase1-tokens --run "$(CONTEXT_V2_AUDIT_DIR)"

context-v2-run: ## Run four full/selected-v2 validation arms using the pinned GPU model
	$(UV) run --locked --extra model logmind phase1-run --dataset "$(FROZEN_DIR)" --experiment "$(CONTEXT_V2_CONFIG)" --model-config "$(MODEL_CONFIG)" --output "$(CONTEXT_V2_RUN_DIR)"

phase1-final-lock: ## Create a new immutable candidate/source/benchmark lock on CPU; refuses replacement
	$(UV) run --locked logmind phase1-final-lock --output "$(PHASE1_FINAL_LOCK)"

phase1-final-run: ## Run locked paired test confirmation and three-repetition cold/warm GPU benchmarks
	$(UV) run --locked --extra model logmind phase1-final-run --lock "$(PHASE1_FINAL_LOCK)" --output "$(PHASE1_FINAL_RUN_DIR)"

.PHONY: web-showcase
# Explicit kubeconfig/context opt in to bounded get/logs collection. No cluster writes.
# Example: make web-showcase KUBE_CONFIG=~/.kube/booklet.sa-k3s.yaml KUBE_CONTEXT=default
web-showcase: ## Start trained-adapter UI and read-only live collector (set KUBE_CONFIG/KUBE_CONTEXT)
	@test -n "$(KUBE_CONFIG)" -a -n "$(KUBE_CONTEXT)" || { echo "Set KUBE_CONFIG and KUBE_CONTEXT"; exit 1; }
	$(UV) run --locked --extra web --extra model --extra training logmind-web --port "$(WEB_PORT)" --kubeconfig "$(KUBE_CONFIG)" --kube-context "$(KUBE_CONTEXT)"

# Candidate preparation is independent of the original locked training experiment.
# --no-sync retains installed CUDA/web extras; run setup first.
ABSTENTION_DATA_DIR ?= data/abstention/v2
ABSTENTION_MANIFEST_SHA256 ?= 845ca768633402dca615a866d2148c620da75687d2260100cbab5e5773768b27
ABSTENTION_AUDIT ?= experiments/runs/abstention-v2-token-audit.json
.PHONY: abstention-data abstention-verify abstention-token-audit
abstention-data: ## Build a new abstention candidate; set ABSTENTION_DATA_DIR to a new directory
	$(UV) run --locked --no-sync python -m logmind.abstention_data --output "$(ABSTENTION_DATA_DIR)" --seed 42

abstention-verify: ## Verify candidate inventory, supervision, split boundaries, and manifest pin
	$(UV) run --locked --no-sync python -m logmind.abstention_data --output "$(ABSTENTION_DATA_DIR)" --verify --expected-sha256 "$(ABSTENTION_MANIFEST_SHA256)"

abstention-token-audit: ## Audit train-only token lengths offline; requires cached tokenizer/model extra
	$(UV) run --locked --no-sync python scripts/audit_abstention_v2.py --dataset "$(ABSTENTION_DATA_DIR)" --output "$(ABSTENTION_AUDIT)"

ABSTENTION_LOCK ?= experiments/configs/abstention-lora-v2.json
ABSTENTION_RUN ?= experiments/runs/abstention-lora-v2
.PHONY: abstention-lock abstention-lock-verify abstention-train
abstention-lock: ## Lock v2 data, runtime, protocol, and sources before gradients; refuses replacement
	$(UV) run --locked --no-sync python -m logmind.abstention_training lock --lock "$(ABSTENTION_LOCK)"

abstention-lock-verify: ## Verify the v2 executable protocol without loading weights or training
	$(UV) run --locked --no-sync python -m logmind.abstention_training verify --lock "$(ABSTENTION_LOCK)"

abstention-train: ## Train/evaluate locked v2 adapter and controls in a new run directory
	$(UV) run --locked --no-sync python -m logmind.abstention_training run --lock "$(ABSTENTION_LOCK)" --output "$(ABSTENTION_RUN)"
