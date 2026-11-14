"""Locked train/validation orchestration. This module has no test-inference mode."""

import importlib.metadata
import json
import platform
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from logmind.jsonl import read_incidents
from logmind.phase1 import save, sha
from logmind.phase1_final import inventory
from logmind.pipeline import evaluate_files
from logmind.training_plan import select_checkpoint, verify_plan

PLAN_PIN = "f10f7806c801354998595c1b2a37d7b2b3dd78afbcc3e5ceace8fa9e8fee6b58"
PLAN_PATH = "experiments/configs/phase2-lora-v1.json"
EXTRA_FILES = (
    "Makefile",
    PLAN_PATH,
    "tests/test_training_pilot.py",
    "tests/test_training_targets.py",
    "tests/test_training_plan.py",
    "tests/test_training_runner.py",
    "tests/test_training_runtime.py",
    "tests/conftest.py",
    "tests/fixtures/incident.jsonl",
)


def runtime_versions():
    versions = {
        p: importlib.metadata.version(p)
        for p in ("torch", "transformers", "peft", "accelerate", "psutil", "numpy", "safetensors")
    }
    for package, expected in {
        "torch": "2.7.1+cu128",
        "transformers": "4.57.6",
        "peft": "0.17.1",
    }.items():
        if versions[package] != expected:
            raise ValueError(f"Wrong {package} runtime: {versions[package]}")
    return {"python": platform.python_version(), **versions}


def execution_files(project, plan):
    return sorted(
        {
            *plan["pinned_preparation_files"],
            *EXTRA_FILES,
            *(str(p.relative_to(project)) for p in (project / "src/logmind").rglob("*.py")),
        }
    )


def new_output(project, output):
    output = output.resolve()
    if output.exists():
        raise ValueError("Output must be new; overwrite/resume is unsupported")
    if any(
        output.is_relative_to((project / p).resolve())
        for p in ("data", "src", "experiments/reports")
    ):
        raise ValueError("Output cannot be inside data, source or published reports")
    return output


def scientific_plan(project):
    path = project / PLAN_PATH
    if sha(path.read_bytes()) != PLAN_PIN:
        raise ValueError("Published scientific plan checksum changed")
    return verify_plan(project, path)


def create_execution_lock(project: Path, output: Path):
    project = project.resolve()
    output = new_output(project, output)
    plan = scientific_plan(project)
    lock = {
        "experiment_id": "phase2-lora-execution-v1",
        "scope": "train_and_validation_only",
        "locked_at_utc": datetime.now(UTC).isoformat(),
        "client_date": "2026-11-14",
        "scientific_plan_sha256": PLAN_PIN,
        "runtime_versions": runtime_versions(),
        "files": {
            name: sha((project / name).read_bytes()) for name in execution_files(project, plan)
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as stream:
        stream.write(json.dumps(lock, indent=2) + "\n")
    return lock


def verify_execution_lock(project: Path, path: Path):
    project = project.resolve()
    lock = json.loads(path.read_bytes())
    if (lock.get("experiment_id"), lock.get("scope"), lock.get("scientific_plan_sha256")) != (
        "phase2-lora-execution-v1",
        "train_and_validation_only",
        PLAN_PIN,
    ):
        raise ValueError("Unknown execution lock/scope/plan")
    plan = scientific_plan(project)
    if set(lock.get("files", {})) != set(execution_files(project, plan)):
        raise ValueError("Executable file inventory changed")
    for name, digest in lock["files"].items():
        if sha((project / name).read_bytes()) != digest:
            raise ValueError(f"Execution source/configuration changed: {name}")
    if lock.get("runtime_versions") != runtime_versions():
        raise ValueError("Installed training runtime changed")
    return lock


def prepare_training(project: Path, output: Path, lock_path: Path):
    project = project.resolve()
    output = new_output(project, output)
    verify_execution_lock(project, lock_path)
    output.mkdir(parents=True)
    shutil.copyfile(lock_path, output / "execution-lock.json")
    save(output / "request.json", {"project": str(project), "scope": "train_and_validation_only"})
    plan = scientific_plan(project)
    for split in ("train", "validation"):
        shutil.copyfile(project / f"data/frozen/v1/{split}.jsonl", output / f"{split}.jsonl")
    train = read_incidents(output / "train.jsonl")
    warmup = next(i for i in train if i.id == plan["discarded_warmup_train_id"])
    (output / "warmup.jsonl").write_text(warmup.model_dump_json() + "\n")
    audit = project / "experiments/reports/phase2-targets-v2/targets.jsonl"
    shutil.copyfile(audit, output / "targets.jsonl")
    snapshot = output / "reproduction"
    lock = json.loads(lock_path.read_bytes())
    for name in [*lock["files"], "README.md"]:
        destination = snapshot / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(project / name, destination)
    shutil.copyfile(lock_path, snapshot / "experiments/configs/phase2-lora-execution-v1.json")
    for relative in (
        "data/frozen/v1",
        "experiments/reports/phase2-targets-v2",
        "experiments/reports/phase1-final-v1",
    ):
        shutil.copytree(project / relative, snapshot / relative)
    save(output / "progress.json", {"status": "prepared", "scope": "train_and_validation_only"})
    return output


def verify_prepared(output):
    request = json.loads((output / "request.json").read_bytes())
    project = Path(request["project"])
    if request.get("scope") != "train_and_validation_only":
        raise ValueError("Worker scope excludes test inference")
    if Path(__file__).resolve() != project / "src/logmind/training_runner.py":
        raise ValueError("Loaded execution code differs from requested checkout")
    verify_execution_lock(project, output / "execution-lock.json")
    plan = scientific_plan(project)
    for split in ("train", "validation"):
        if sha((output / f"{split}.jsonl").read_bytes()) != plan["split_sha256"][split]:
            raise ValueError("Worker split input changed")
        if any(i.split != split for i in read_incidents(output / f"{split}.jsonl")):
            raise ValueError("Worker split isolation failed")
    warmup = read_incidents(output / "warmup.jsonl")
    canonical = next(
        i
        for i in read_incidents(output / "train.jsonl")
        if i.id == plan["discarded_warmup_train_id"]
    )
    if warmup != [canonical]:
        raise ValueError("Train warmup changed")
    if (output / "targets.jsonl").read_bytes() != (
        project / "experiments/reports/phase2-targets-v2/targets.jsonl"
    ).read_bytes():
        raise ValueError("Approved train target artifact changed")
    return project, plan


def verify_checkpoint(output, item):
    epoch = item["epoch"]
    if type(epoch) is not int or epoch not in (1, 2, 3):
        raise ValueError("Unexpected checkpoint epoch")
    directory = output / "checkpoints" / f"epoch-{epoch}"
    inventory(directory, item["inventory_sha256"])
    manifest = json.loads((directory / "manifest.json").read_bytes())
    if manifest.get("epoch") != epoch or manifest.get("execution_lock_sha256") != sha(
        (output / "execution-lock.json").read_bytes()
    ):
        raise ValueError("Checkpoint source/epoch identity changed")
    if (
        manifest.get("scientific_plan_sha256") != PLAN_PIN
        or manifest.get("optimizer_steps") != epoch * 13
    ):
        raise ValueError("Checkpoint plan/schedule identity changed")
    from logmind.training_plan import SETTINGS

    config = json.loads((directory / "adapter_config.json").read_bytes())
    expected = {
        "r": SETTINGS["rank"],
        "lora_alpha": SETTINGS["alpha"],
        "lora_dropout": SETTINGS["dropout"],
        "bias": "none",
        "task_type": "CAUSAL_LM",
        "revision": "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e",
        "base_model_name_or_path": "Qwen/Qwen3-1.7B",
    }
    if any(config.get(k) != v for k, v in expected.items()) or set(
        config.get("target_modules", [])
    ) != set(SETTINGS["target_modules"]):
        raise ValueError("Checkpoint adapter/base configuration changed")
    if manifest.get("targets_sha256") != sha((output / "targets.jsonl").read_bytes()):
        raise ValueError("Checkpoint supervised targets changed")
    return directory


def finalize_validation(output):
    verify_prepared(output)
    progress = json.loads((output / "train-validation-progress.json").read_bytes())
    if (
        progress.get("status") != "complete"
        or progress.get("optimizer_steps") != 39
        or len(progress.get("microbatches", [])) != 150
    ):
        raise ValueError("Training did not finish all 39 updates / 150 microbatches")
    items = json.loads((output / "checkpoints.json").read_bytes())
    if [item["epoch"] for item in items] != [1, 2, 3]:
        raise ValueError("All three epoch checkpoints are required")
    metrics = {}
    for item in items:
        verify_checkpoint(output, item)
        epoch = item["epoch"]
        directory = output / "validation" / f"epoch-{epoch}"
        fresh, _ = evaluate_files(output / "validation.jsonl", directory / "records.jsonl")
        context = fresh["run"]["environment"]
        if context.get("checkpoint") != item or context.get("execution_lock_sha256") != sha(
            (output / "execution-lock.json").read_bytes()
        ):
            raise ValueError("Validation records refer to another checkpoint/source lock")
        saved = json.loads((directory / "metrics.json").read_bytes())
        if any(saved.get(k) != v for k, v in fresh.items()):
            raise ValueError("Saved validation metrics differ from raw records")
        metrics[epoch] = fresh
    base, _ = evaluate_files(output / "validation.jsonl", output / "validation/base/records.jsonl")
    if base["n"] != 50:
        raise ValueError("Base validation must retain all 50 cases")
    epoch = select_checkpoint(metrics)
    decision = {
        "status": "validation_selected_pending_final_execution_lock",
        "selected_epoch": epoch,
        "selected_checkpoint": items[epoch - 1],
        "validation_metrics": metrics,
        "base_validation_metrics": base,
        "scientific_plan_sha256": PLAN_PIN,
        "execution_lock_sha256": sha((output / "execution-lock.json").read_bytes()),
        "test_inference_performed": False,
    }
    save(output / "selection.json", decision)
    return decision


def run_training(project: Path, output: Path, lock_path: Path, worker=subprocess.run):
    output = prepare_training(project, output, lock_path)
    try:
        for mode in ("base-validation", "train-validation"):
            save(output / "progress.json", {"status": "running", "stage": mode})
            worker([sys.executable, "-m", "logmind.training_runner", mode, str(output)], check=True)
        decision = finalize_validation(output)
        save(
            output / "progress.json",
            {
                "status": "complete",
                "selected_epoch": decision["selected_epoch"],
                "test_inference_performed": False,
            },
        )
        return decision
    except Exception as exc:
        save(
            output / "progress.json",
            {
                "status": "failed",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "resume_supported": False,
            },
        )
        raise


def main():
    mode, path = sys.argv[1:]
    if mode not in ("base-validation", "train-validation"):
        raise ValueError("Worker supports only base-validation or train-validation")
    output = Path(path).resolve()
    project, plan = verify_prepared(output)  # Before importing/loading the model runtime.
    with (output / f"{mode}.started").open("x"):
        pass
    from logmind.training_worker import execute

    execute(project, output, plan, mode)


if __name__ == "__main__":
    main()
