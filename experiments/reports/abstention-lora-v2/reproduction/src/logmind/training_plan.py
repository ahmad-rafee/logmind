"""Immutable scientific plan and deterministic validation-only checkpoint selection.

The later training runner must separately lock its complete executable sources
before gradients. This plan fixes decisions without pretending that runner exists.
"""

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from logmind.freezing import verify_frozen
from logmind.phase1 import sha
from logmind.phase1_final import DATA_PIN, MODEL_PIN, inventory
from logmind.training_targets import summarize_target_reviews

AUDIT_PIN = "2551efc76634e378864e21720faab9cd64e8adafc01c585e4e26a714899d3ef7"
PHASE1_PIN = "20ef92e8b7f8f9dbfd0e98dc4313b19bb4ad7c71aab48affbef9e4de5c16d732"
SETTINGS = {
    "experiment_id": "phase2-lora-v1",
    "target_version": "gold-excerpts-v2",
    "method": "bf16_lora",
    "rank": 8,
    "alpha": 16,
    "dropout": 0.05,
    "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    "bias": "none",
    "adapter_dtype": "float32",
    "base_dtype": "bfloat16",
    "attention": "sdpa",
    "threads": 4,
    "seed": 42,
    "epochs": 3,
    "batch_size": 1,
    "gradient_accumulation": 4,
    "tail_accumulation": "divide_by_actual_group_size",
    "optimizer": "adamw",
    "learning_rate": 0.0002,
    "weight_decay": 0.0,
    "betas": [0.9, 0.999],
    "eps": 1e-8,
    "foreach": False,
    "max_grad_norm": 1.0,
    "scheduler": "none",
    "gradient_checkpointing": "non_reentrant",
    "use_cache_during_training": False,
    "loss": "mean_answer_plus_eos_cross_entropy_then_mean_examples_in_accumulation_group",
    "shuffle": "python_random_Random_42_plus_zero_based_epoch_on_original_train_order",
    "max_sequence_tokens": 8192,
    "max_new_tokens": 512,
    "max_input_tokens": 16384,
    "do_sample": False,
    "enable_thinking": False,
    "prompt": "zero-shot-v1_full_original_json",
    "context_selection": False,
    "quantization": False,
    "packing": False,
    "truncation": False,
    "checkpoints": "adapter_safetensors_after_each_epoch_1_2_3",
    "validation": "all_50_cases_after_each_epoch_and_one_fresh_base_control",
    "selection": [
        "highest_validation_correct_count",
        "highest_valid_output_count",
        "earliest_epoch",
    ],
    "early_stopping": False,
    "resume": False,
    "hyperparameter_search": False,
    "final_confirmation": "all_50_test_cases_once_per_arm_after_adapter_hash_lock",
    "final_arms": ["zero-shot-v1", "lora-v1"],
    "final_review": "unchanged_preregistered_outcome_stratified_policy_per_arm",
    "benchmark": "prior_fixed_eight_test_cases_three_cold_and_three_warm_repetitions_per_arm",
    "runtime_source_lock_required_before_training": True,
    "selected_adapter_lock_required_before_final_test": True,
}
PINNED_FILES = (
    "pyproject.toml",
    "uv.lock",
    ".python-version",
    "experiments/PHASE2_TRAINING_PROTOCOL.md",
    "experiments/REVIEW_PROTOCOL.md",
    "experiments/PHASE2_TARGET_REPORT.md",
    "experiments/configs/qwen3-1.7b-zero-shot-v1.json",
    "src/logmind/training_targets.py",
    "src/logmind/training_pilot.py",
    "src/logmind/training_plan.py",
    "src/logmind/prompts.py",
    "src/logmind/schemas.py",
    "src/logmind/local_model.py",
    "src/logmind/evaluation.py",
    "src/logmind/pipeline.py",
    "src/logmind/review.py",
    "src/logmind/benchmark.py",
    "src/logmind/phase1.py",
    "src/logmind/phase1_final.py",
    "src/logmind/jsonl.py",
    "src/logmind/freezing.py",
)


def select_checkpoint(metrics_by_epoch):
    """No test metrics or prose review influence checkpoint selection."""
    if set(metrics_by_epoch) != {1, 2, 3}:
        raise ValueError("Selection requires all three epoch validation metrics")
    for metrics in metrics_by_epoch.values():
        if metrics.get("n") != 50:
            raise ValueError("Validation must retain all 50 cases")
        correct, valid = metrics.get("correct"), metrics.get("valid_outputs")
        if not (
            type(correct) is int
            and type(valid) is int
            and 0 <= correct <= valid <= 50
            and metrics.get("accuracy") == correct / 50
        ):
            raise ValueError("Invalid full-denominator validation counts")
    return max(
        metrics_by_epoch,
        key=lambda epoch: (
            metrics_by_epoch[epoch]["correct"],
            metrics_by_epoch[epoch]["valid_outputs"],
            -epoch,
        ),
    )


def create_plan(project: Path, output: Path):
    project, output = project.resolve(), output.resolve()
    if output.exists():
        raise ValueError("Training plan already exists; do not replace a locked plan")
    if any(
        output.is_relative_to((project / p).resolve())
        for p in ("data", "src", "experiments/reports")
    ):
        raise ValueError("Training plan cannot overwrite data, source or reports")
    dataset = project / "data/frozen/v1"
    verify_frozen(dataset, DATA_PIN)
    audit = project / "experiments/reports/phase2-targets-v2"
    inventory(audit, AUDIT_PIN)
    reviews = summarize_target_reviews(audit, audit / "reviews-completed.jsonl")
    if (
        reviews != json.loads((audit / "review-summary.json").read_bytes())
        or reviews["reviewed_targets"] != 50
    ):
        raise ValueError("Training targets lack complete matching approval")
    phase1 = project / "experiments/reports/phase1-final-v1"
    inventory(phase1, PHASE1_PIN)
    prior = json.loads((phase1 / "lock.json").read_bytes())
    warmup = json.loads((phase1 / "warmup-input.jsonl").read_bytes())
    model = project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    if sha(model.read_bytes()) != MODEL_PIN:
        raise ValueError("Base model configuration differs")
    plan = {
        "status": "scientific_plan_locked_before_full_training_implementation",
        "locked_at_utc": datetime.now(UTC).isoformat(),
        "client_date": "2026-11-14",
        "settings": deepcopy(SETTINGS),
        "dataset_manifest_sha256": DATA_PIN,
        "split_sha256": {
            split: sha((dataset / f"{split}.jsonl").read_bytes())
            for split in ("train", "validation", "test")
        },
        "audit_archive_sha256": AUDIT_PIN,
        "review_summary": reviews,
        "phase1_archive_sha256": PHASE1_PIN,
        "benchmark_incident_ids": prior["benchmark_incident_ids"],
        "discarded_warmup_train_id": warmup["id"],
        "pinned_preparation_files": {
            name: sha((project / name).read_bytes()) for name in PINNED_FILES
        },
        "expected_train_cases": 50,
        "expected_optimizer_steps_per_epoch": 13,
        "expected_total_optimizer_steps": 39,
        "prior_test_visibility": (
            "Phase 0/1 reports, reviews and UI already exposed this split; "
            "not a new blinded holdout."
        ),
        "execution_gate": (
            "Before gradients, the implemented/tested runner must verify an immutable "
            "snapshot of all executable sources, configuration and dependencies "
            "against this scientific plan."
        ),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(plan, indent=2) + "\n")
    return plan


def verify_plan(project: Path, path: Path):
    plan = json.loads(path.read_bytes())
    if plan.get("settings") != SETTINGS or plan.get("dataset_manifest_sha256") != DATA_PIN:
        raise ValueError("Unknown or changed training settings/data pin")
    pins = plan.get("pinned_preparation_files", {})
    if set(pins) != set(PINNED_FILES):
        raise ValueError("Incomplete preparation source/protocol/dependency pins")
    for name, digest in pins.items():
        if sha((project / name).read_bytes()) != digest:
            raise ValueError(f"Pinned preparation file changed: {name}")
    verify_frozen(project / "data/frozen/v1", DATA_PIN)
    if (
        plan.get("audit_archive_sha256") != AUDIT_PIN
        or plan.get("phase1_archive_sha256") != PHASE1_PIN
    ):
        raise ValueError("Archive pin changed")
    inventory(project / "experiments/reports/phase2-targets-v2", AUDIT_PIN)
    inventory(project / "experiments/reports/phase1-final-v1", PHASE1_PIN)
    audit = project / "experiments/reports/phase2-targets-v2"
    reviews = summarize_target_reviews(audit, audit / "reviews-completed.jsonl")
    if plan.get("review_summary") != reviews:
        raise ValueError("Approved target review summary changed")
    prior = json.loads((project / "experiments/reports/phase1-final-v1/lock.json").read_bytes())
    if plan.get("benchmark_incident_ids") != prior["benchmark_incident_ids"]:
        raise ValueError("Fixed benchmark IDs changed")
    warmup = json.loads(
        (project / "experiments/reports/phase1-final-v1/warmup-input.jsonl").read_bytes()
    )
    if plan.get("discarded_warmup_train_id") != warmup["id"]:
        raise ValueError("Fixed train warmup changed")
    if any(
        plan.get(key) != expected
        for key, expected in {
            "status": "scientific_plan_locked_before_full_training_implementation",
            "expected_train_cases": 50,
            "expected_optimizer_steps_per_epoch": 13,
            "expected_total_optimizer_steps": 39,
        }.items()
    ):
        raise ValueError("Training schedule or plan status changed")
    for split, digest in plan.get("split_sha256", {}).items():
        if (
            split not in ("train", "validation", "test")
            or sha((project / f"data/frozen/v1/{split}.jsonl").read_bytes()) != digest
        ):
            raise ValueError("Split checksum changed")
    if set(plan.get("split_sha256", {})) != {"train", "validation", "test"}:
        raise ValueError("Incomplete split pins")
    return plan
