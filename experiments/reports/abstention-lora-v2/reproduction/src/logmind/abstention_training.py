"""Locked v2 train/validation orchestration and post-selection confirmation."""

import argparse
import fcntl
import json
import shutil
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

from logmind.abstention_data import sha, target, verify
from logmind.evaluation import parse_response
from logmind.jsonl import read_incidents, read_jsonl
from logmind.local_model import read_config
from logmind.phase1_final import MODEL_PIN, inventory
from logmind.prompts import messages
from logmind.schemas import PredictionRecord
from logmind.training_plan import SETTINGS
from logmind.training_runner import runtime_versions
from logmind.web.adapter import provenance
from logmind.web.evidence_check import assess
from logmind.web.jobs import atomic_json

DATA = "data/abstention/v2"
DATA_PIN = "845ca768633402dca615a866d2148c620da75687d2260100cbab5e5773768b27"
PROTOCOL = "experiments/ABSTENTION_V2_TRAINING_PROTOCOL.md"
MODEL = "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
ARMS = ("base", "old-lora", "new-lora")
TRAIN_KEYS = (
    "rank",
    "alpha",
    "dropout",
    "target_modules",
    "bias",
    "adapter_dtype",
    "base_dtype",
    "attention",
    "threads",
    "seed",
    "epochs",
    "batch_size",
    "gradient_accumulation",
    "learning_rate",
    "weight_decay",
    "betas",
    "eps",
    "foreach",
    "max_grad_norm",
    "gradient_checkpointing",
    "max_sequence_tokens",
)
POLICY = {
    "experiment": "abstention-lora-v2",
    "data_manifest_sha256": DATA_PIN,
    "initialization": "fresh_pinned_base_not_previous_adapter",
    "target": "bounded-root-v3",
    "training": {k: SETTINGS[k] for k in TRAIN_KEYS},
    "updates": 39,
    "microbatches": 150,
    "validation_n": 36,
    "test_n": 36,
    "checkpoint_selection": (
        "max_min_failure_and_abstention_correct_then_total_then_valid_then_earliest"
    ),
    "inference": "original_zero-shot-v1_greedy_512_full_input_no_enforcement_no_screen_override",
    "test_order": list(ARMS),
    "test_policy": "once_each_arm_after_selected_tensor_hash_lock",
    "structured_secondary": "not_run_in_this_experiment",
    "improvement_criteria": [
        "normal_target_abstention_failures_lower_than_original",
        "normal_target_valid_false_failure_claims_not_higher_than_original",
        "failure_correct_at_least_max_12_and_original",
        "abstention_correct_at_least_12",
        "invalid_outputs_not_higher_than_original",
    ],
}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(path, value)


def source_files(project):
    return sorted(
        {
            *(str(p.relative_to(project)) for p in (project / "src/logmind").rglob("*.py")),
            *(str(p.relative_to(project)) for p in (project / DATA).rglob("*") if p.is_file()),
            "Makefile",
            "scripts/audit_abstention_v2.py",
            PROTOCOL,
            MODEL,
            "pyproject.toml",
            "uv.lock",
            ".python-version",
            "tests/test_abstention_training.py",
            "tests/test_training_runtime.py",
            "experiments/ABSTENTION_V2_TOKEN_AUDIT.json",
        }
    )


def create_lock(project, output):
    if output.exists():
        raise ValueError("Lock already exists")
    verify(project / DATA, DATA_PIN)
    if sha((project / MODEL).read_bytes()) != MODEL_PIN:
        raise ValueError("Pinned model configuration changed")
    adapter = provenance(project, verify=True)
    lock = {
        "policy": deepcopy(POLICY),
        "runtime": runtime_versions(),
        "old_adapter": adapter,
        "files": {name: sha((project / name).read_bytes()) for name in source_files(project)},
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as stream:
        stream.write(json.dumps(lock, indent=2) + "\n")
    return lock


def verify_lock(project, path):
    lock = json.loads(path.read_bytes())
    if lock["policy"] != POLICY or lock["runtime"] != runtime_versions():
        raise ValueError("Unknown or changed v2 policy/runtime")
    if set(lock["files"]) != set(source_files(project)):
        raise ValueError("V2 source inventory changed")
    for name, digest in lock["files"].items():
        if sha((project / name).read_bytes()) != digest:
            raise ValueError(f"V2 locked file changed: {name}")
    verify(project / DATA, DATA_PIN)
    if provenance(project, verify=True) != lock["old_adapter"]:
        raise ValueError("Original adapter changed")
    return lock


def encode(incident, tokenizer):
    answer = target(incident).model_dump_json()
    prompt = tokenizer.apply_chat_template(
        messages(incident.to_prompt_input()),
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    prompt_ids = tokenizer.encode(prompt, add_special_tokens=False)
    answer_ids = tokenizer.encode(answer, add_special_tokens=False)
    if tokenizer.eos_token_id is None:
        raise ValueError("Native EOS required")
    answer_ids.append(tokenizer.eos_token_id)
    if len(answer_ids) > 512 or len(prompt_ids) + len(answer_ids) > 8192:
        raise ValueError("Train length exceeds untruncated protocol")
    return {
        "incident_id": incident.id,
        "split": "train",
        "prompt_tokens": len(prompt_ids),
        "input_ids": prompt_ids + answer_ids,
        "target": answer,
    }


def summarize(incidents, records):
    if len(records) != len(incidents) or {r.incident_id for r in records} != {
        r.id for r in incidents
    }:
        raise ValueError("Full prediction denominator required")
    by_id = {r.incident_id: r for r in records}
    counts = {
        "n": len(incidents),
        "failure_n": 0,
        "failure_correct": 0,
        "abstention_n": 0,
        "abstention_correct": 0,
        "valid": 0,
        "normal_target_n": 0,
        "normal_correct_abstentions": 0,
        "normal_false_failure_claims": 0,
        "normal_invalid": 0,
        "screen_unsupported": 0,
        "scenarios": {},
    }
    for incident in incidents:
        record = by_id[incident.id]
        parsed = parse_response(
            record.raw_response, incident.to_prompt_input(), record.run, record.elapsed_seconds
        )
        if (
            parsed.prediction != record.prediction
            or parsed.parse_errors != record.parse_errors
            or parsed.schema_errors != record.schema_errors
            or parsed.reference_errors != record.reference_errors
        ):
            raise ValueError("Prediction envelope differs from authoritative raw response")
        valid = bool(record.prediction) and not (
            record.parse_errors or record.schema_errors or record.reference_errors
        )
        counts["valid"] += int(valid)
        negative = incident.category == "insufficient_evidence"
        correct = bool(
            valid
            and record.prediction.category == incident.category
            and (not negative or record.prediction.uncertain)
        )
        group = "abstention" if negative else "failure"
        counts[group + "_n"] += 1
        counts[group + "_correct"] += int(correct)
        normal = any(
            incident.scenario_id.endswith("-" + f)
            for f in (
                "running_service",
                "completed_job",
                "recovered_attempt",
                "unrelated_container",
            )
        )
        if normal:
            counts["normal_target_n"] += 1
            counts["normal_correct_abstentions"] += int(correct)
            counts["normal_invalid"] += int(not valid)
            counts["normal_false_failure_claims"] += int(
                valid and record.prediction.category != "insufficient_evidence"
            )
        scenario = counts["scenarios"].setdefault(incident.scenario_id, {"n": 0, "correct": 0})
        scenario["n"] += 1
        scenario["correct"] += int(correct)
        counts["screen_unsupported"] += (
            assess(incident.to_prompt_input(), record)["status"] == "unsupported"
        )
    counts["correct"] = counts["failure_correct"] + counts["abstention_correct"]
    return counts


def select_checkpoint(metrics):
    if set(metrics) != {1, 2, 3}:
        raise ValueError("All three validation checkpoints required")
    for row in metrics.values():
        if row["n"] != 36 or row["failure_n"] != 18 or row["abstention_n"] != 18:
            raise ValueError("Wrong validation denominator")
    return max(
        metrics,
        key=lambda e: (
            min(metrics[e]["failure_correct"], metrics[e]["abstention_correct"]),
            metrics[e]["correct"],
            metrics[e]["valid"],
            -e,
        ),
    )


def prepare(project, output, lock_path):
    if output.exists() or any(
        output.is_relative_to(project / p) for p in ("src", "data", "experiments/reports")
    ):
        raise ValueError("Run needs a new directory outside source/data/reports")
    lock = verify_lock(project, lock_path)
    output.mkdir(parents=True)
    shutil.copyfile(lock_path, output / "lock.json")
    snapshot = output / "reproduction"
    for name in lock["files"]:
        destination = snapshot / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(project / name, destination)
    for split in ("train", "validation"):
        shutil.copyfile(project / DATA / f"{split}.jsonl", output / f"{split}.jsonl")
    shutil.copyfile(project / MODEL, output / "model-config.json")
    from transformers import AutoTokenizer

    config = read_config(output / "model-config.json")
    tokenizer = AutoTokenizer.from_pretrained(
        config.model_id,
        revision=config.tokenizer_revision,
        trust_remote_code=False,
        local_files_only=True,
    )
    examples = [encode(r, tokenizer) for r in read_incidents(output / "train.jsonl")]
    approved = [
        json.loads(line)
        for line in (project / DATA / "train-targets.jsonl").read_text().splitlines()
    ]
    if [json.loads(e["target"]) for e in examples] != approved:
        raise ValueError("Approved v2 supervision changed")
    (output / "train-tokens.jsonl").write_text("".join(json.dumps(e) + "\n" for e in examples))
    save(
        output / "request.json",
        {
            "project": str(project),
            "lock_sha256": sha(lock_path.read_bytes()),
            "inputs": {
                name: sha((output / name).read_bytes())
                for name in (
                    "train.jsonl",
                    "validation.jsonl",
                    "model-config.json",
                    "train-tokens.jsonl",
                )
            },
        },
    )
    return lock


def verify_prepared(output):
    request = json.loads((output / "request.json").read_bytes())
    project = Path(request["project"])
    if sha((output / "lock.json").read_bytes()) != request["lock_sha256"]:
        raise ValueError("Prepared v2 execution lock changed")
    lock = verify_lock(project, output / "lock.json")
    expected = {"train.jsonl", "validation.jsonl", "model-config.json", "train-tokens.jsonl"}
    if set(request["inputs"]) != expected:
        raise ValueError("Incomplete prepared v2 input inventory")
    for local, original in (
        ("train.jsonl", DATA + "/train.jsonl"),
        ("validation.jsonl", DATA + "/validation.jsonl"),
        ("model-config.json", MODEL),
    ):
        if request["inputs"][local] != lock["files"][original]:
            raise ValueError("Prepared split/config differs from locked source")
    if (output / "test.jsonl").exists() and sha((output / "test.jsonl").read_bytes()) != lock[
        "files"
    ][DATA + "/test.jsonl"]:
        raise ValueError("Confirmation test differs from locked source")
    for name, digest in request["inputs"].items():
        if sha((output / name).read_bytes()) != digest:
            raise ValueError(f"Prepared v2 input changed: {name}")
    return project


def verify_checkpoint(output, checkpoint):
    path = output / "checkpoints" / f"epoch-{checkpoint['epoch']}"
    inventory(path, checkpoint["inventory_sha256"])
    metadata = json.loads((path / "manifest.json").read_bytes())
    expected = {k: v for k, v in checkpoint.items() if k != "inventory_sha256"}
    if metadata != expected or (
        metadata["optimizer_steps"] != metadata["epoch"] * 13
        or metadata["execution_lock_sha256"] != sha((output / "lock.json").read_bytes())
        or metadata["training_tokens_sha256"] != sha((output / "train-tokens.jsonl").read_bytes())
        or metadata["dataset_manifest_sha256"] != DATA_PIN
    ):
        raise ValueError("V2 checkpoint provenance changed")
    return path


def selection_lock(output):
    verify_prepared(output)
    metrics = {
        e: json.loads((output / "validation" / f"epoch-{e}" / "summary.json").read_bytes())
        for e in (1, 2, 3)
    }
    inputs = read_incidents(output / "validation.jsonl")
    for e in (1, 2, 3):
        rows = list(
            read_jsonl(output / "validation" / f"epoch-{e}" / "records.jsonl", PredictionRecord)
        )
        if any(
            r.run.dataset_sha256 != sha((output / "validation.jsonl").read_bytes()) for r in rows
        ):
            raise ValueError("Validation record input provenance changed")
        actual = summarize(inputs, rows)
        if any(metrics[e].get(k) != v for k, v in actual.items()):
            raise ValueError("Validation summary differs from raw predictions")
    training = json.loads((output / "train-progress.json").read_bytes())
    if (
        training["status"] != "complete"
        or training["optimizer_steps"] != 39
        or len(training["microbatches"]) != 150
    ):
        raise ValueError("All training updates are required before selection")
    epoch = select_checkpoint(metrics)
    checkpoints = json.loads((output / "checkpoints.json").read_bytes())
    if [c["epoch"] for c in checkpoints] != [1, 2, 3]:
        raise ValueError("All checkpoint identities required")
    for checkpoint in checkpoints:
        verify_checkpoint(output, checkpoint)
    chosen = next(c for c in checkpoints if c["epoch"] == epoch)
    adapter = output / "checkpoints" / f"epoch-{epoch}"
    inventory(adapter, chosen["inventory_sha256"])
    selection = {
        "selected_epoch": epoch,
        "checkpoint": chosen,
        "tensor_sha256": sha((adapter / "adapter_model.safetensors").read_bytes()),
        "lock_sha256": sha((output / "lock.json").read_bytes()),
        "validation": metrics,
    }
    path = output / "selection.json"
    with path.open("x") as stream:
        stream.write(json.dumps(selection, indent=2) + "\n")
    return selection


def run(project, output, lock_path):
    lock = prepare(project, output, lock_path)
    command = [sys.executable, "-m", "logmind.abstention_worker", "--root", str(output)]
    # Share the workbench GPU mutex; browser jobs remain cancellable but cannot start concurrently.
    gpu_lock = project / "experiments/runs/web/.worker.lock"
    gpu_lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        with gpu_lock.open("a+") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            handle.seek(0)
            handle.truncate()
            handle.write("another-server")
            handle.flush()
            for stage in ("train-validation", "base-validation", "old-validation"):
                save(output / "progress.json", {"status": "running", "stage": stage})
                with (output / f"{stage}.log").open("wb") as log:
                    subprocess.run(
                        command + ["--stage", stage],
                        check=True,
                        stdout=log,
                        stderr=log,
                        pass_fds=(handle.fileno(),),
                    )
            selection = selection_lock(output)
            # Only now prepare held-out test inputs and bind the selected checkpoint.
            shutil.copyfile(project / DATA / "test.jsonl", output / "test.jsonl")
            save(
                output / "confirmation-lock.json",
                {
                    "selection_sha256": sha((output / "selection.json").read_bytes()),
                    "test_sha256": sha((output / "test.jsonl").read_bytes()),
                    "checkpoint": selection["checkpoint"],
                    "tensor_sha256": selection["tensor_sha256"],
                    "lock_sha256": sha((output / "lock.json").read_bytes()),
                },
            )
            for arm in ARMS:
                save(output / "progress.json", {"status": "running", "stage": "test", "arm": arm})
                with (output / f"test-{arm}.log").open("wb") as log:
                    subprocess.run(
                        command + ["--stage", "test", "--arm", arm],
                        check=True,
                        stdout=log,
                        stderr=log,
                        pass_fds=(handle.fileno(),),
                    )
        summary = {
            "policy": lock["policy"],
            "selection": selection,
            "test": {
                arm: json.loads((output / "test" / arm / "summary.json").read_bytes())
                for arm in ARMS
            },
        }
        save(output / "summary.json", summary)
        save(output / "progress.json", {"status": "complete"})
    except (Exception, KeyboardInterrupt) as error:
        save(output / "failure.json", {"error": f"{type(error).__name__}: {error}"})
        save(output / "progress.json", {"status": "failed"})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("lock", "verify", "run"))
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    project = Path.cwd().resolve()
    if args.mode == "lock":
        create_lock(project, args.lock)
    elif args.mode == "verify":
        verify_lock(project, args.lock)
    else:
        if args.output is None:
            parser.error("run requires --output")
        run(project, args.output.resolve(), args.lock)


if __name__ == "__main__":
    main()
