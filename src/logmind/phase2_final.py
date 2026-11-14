"""Final-only selected-adapter confirmation; decisions fixed before test generation."""

import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime

from logmind.benchmark import summarize
from logmind.jsonl import read_incidents, write_jsonl
from logmind.phase1 import save, sha
from logmind.phase1_final import inventory
from logmind.pipeline import evaluate_files
from logmind.training_plan import select_checkpoint, verify_plan
from logmind.training_runner import (
    PLAN_PATH,
    PLAN_PIN,
    execution_files,
    new_output,
    runtime_versions,
    verify_checkpoint,
)

ARMS = ("zero-shot-v1", "lora-v1")
TRAINING_PIN = "5c5c38eef0db684dec28bef2d37ef57a63183a2c721fcd4d2e0d7e83b1a7f3ff"
PROTOCOL = "experiments/PHASE2_FINAL_EXECUTION.md"


def selection(project):
    if sha((project / PLAN_PATH).read_bytes()) != PLAN_PIN:
        raise ValueError("Scientific plan changed")
    plan = verify_plan(project, project / PLAN_PATH)
    archive = project / "experiments/reports/phase2-lora-v1-validation"
    inventory(archive, TRAINING_PIN)
    published = json.loads((archive / "selection.json").read_bytes())
    epoch = select_checkpoint({int(k): v for k, v in published["validation_metrics"].items()})
    if epoch != published["selected_epoch"]:
        raise ValueError("Published validation selection differs")
    original = project / "experiments/runs/phase2-lora-v1"
    if (original / "selection.json").read_bytes() != (archive / "selection.json").read_bytes():
        raise ValueError("Original selected-adapter decision changed")
    old = json.loads((archive / "execution-lock.json").read_bytes())
    for name, digest in old["files"].items():
        if sha((archive / "reproduction" / name).read_bytes()) != digest:
            raise ValueError("Captured training execution source changed")
    if old["runtime_versions"] != runtime_versions():
        raise ValueError("Training/final runtime differs")
    directory = verify_checkpoint(original, published["selected_checkpoint"])
    return plan, published, directory


def files(project, plan):
    return sorted(set(execution_files(project, plan)) | {PROTOCOL, "tests/test_phase2_final.py"})


def create_lock(project, output):
    project = project.resolve()
    output = new_output(project, output)
    plan, chosen, _ = selection(project)
    lock = {
        "experiment_id": "phase2-final-v1",
        "locked_at_utc": datetime.now(UTC).isoformat(),
        "client_date": "2026-11-14",
        "scientific_plan_sha256": PLAN_PIN,
        "training_archive_sha256": TRAINING_PIN,
        "selected_epoch": chosen["selected_epoch"],
        "selected_checkpoint": chosen["selected_checkpoint"],
        "validation_metrics": chosen["validation_metrics"],
        "arms": list(ARMS),
        "benchmark_ids": plan["benchmark_incident_ids"],
        "warmup_id": plan["discarded_warmup_train_id"],
        "split_sha256": plan["split_sha256"],
        "runtime_versions": runtime_versions(),
        "repetitions": 3,
        "quality_order": "fresh_base_then_fresh_adapter",
        "cold_order": "alternate_arm_per_case_and_repetition",
        "warm_order": "isolated_base_block_then_isolated_adapter_block_pretest_amendment",
        "prior_test_visibility": plan["prior_test_visibility"],
        "files": {name: sha((project / name).read_bytes()) for name in files(project, plan)},
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as stream:
        stream.write(json.dumps(lock, indent=2) + "\n")
    return lock


def verify_lock(project, path):
    lock = json.loads(path.read_bytes())
    plan, chosen, directory = selection(project)
    expected = {
        "experiment_id": "phase2-final-v1",
        "scientific_plan_sha256": PLAN_PIN,
        "training_archive_sha256": TRAINING_PIN,
        "selected_epoch": chosen["selected_epoch"],
        "selected_checkpoint": chosen["selected_checkpoint"],
        "validation_metrics": chosen["validation_metrics"],
        "arms": list(ARMS),
        "benchmark_ids": plan["benchmark_incident_ids"],
        "warmup_id": plan["discarded_warmup_train_id"],
        "split_sha256": plan["split_sha256"],
        "runtime_versions": runtime_versions(),
        "repetitions": 3,
        "quality_order": "fresh_base_then_fresh_adapter",
        "cold_order": "alternate_arm_per_case_and_repetition",
        "warm_order": "isolated_base_block_then_isolated_adapter_block_pretest_amendment",
        "prior_test_visibility": plan["prior_test_visibility"],
    }
    if any(lock.get(k) != v for k, v in expected.items()) or set(lock.get("files", {})) != set(
        files(project, plan)
    ):
        raise ValueError("Final settings/checkpoint/source inventory changed")
    for name, digest in lock["files"].items():
        if sha((project / name).read_bytes()) != digest:
            raise ValueError(f"Final execution source changed: {name}")
    return lock, directory


def prepare(project, output, lock_path):
    project, output = project.resolve(), output.resolve()
    new_output(project, output)
    lock, adapter = verify_lock(project, lock_path)
    output.mkdir(parents=True)
    shutil.copyfile(lock_path, output / "lock.json")
    shutil.copytree(adapter, output / "adapter")
    shutil.copyfile(
        project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json", output / "model-config.json"
    )
    test = read_incidents(project / "data/frozen/v1/test.jsonl")
    by_id = {i.id: i for i in test}
    for stage, items in (
        ("confirmation", test),
        ("benchmark", [by_id[k] for k in lock["benchmark_ids"]]),
    ):
        root = output / stage
        root.mkdir()
        write_jsonl(root / "inputs.jsonl", items)
        for arm in ARMS:
            (root / arm).mkdir()
    warmup = next(
        i
        for i in read_incidents(project / "data/frozen/v1/train.jsonl")
        if i.id == lock["warmup_id"]
    )
    write_jsonl(output / "warmup.jsonl", [warmup])
    snapshot = output / "reproduction"
    for name in [*lock["files"], "README.md"]:
        destination = snapshot / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(project / name, destination)
    shutil.copyfile(lock_path, snapshot / "experiments/configs/phase2-final-v1.json")
    for relative in (
        "data/frozen/v1",
        "experiments/reports/phase1-final-v1",
        "experiments/reports/phase2-targets-v2",
        "experiments/reports/phase2-lora-v1-validation",
    ):
        shutil.copytree(project / relative, snapshot / relative)
    save(output / "progress.json", {"status": "prepared_before_test_inference"})
    return lock


def verify_prepared(project, root):
    lock, _ = verify_lock(project, root / "lock.json")
    inventory(root / "adapter", lock["selected_checkpoint"]["inventory_sha256"])
    expected_config = project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    if (root / "model-config.json").read_bytes() != expected_config.read_bytes():
        raise ValueError("Copied model configuration changed")
    test = read_incidents(project / "data/frozen/v1/test.jsonl")
    by_id = {i.id: i for i in test}
    for stage, expected in (
        ("confirmation", test),
        ("benchmark", [by_id[k] for k in lock["benchmark_ids"]]),
    ):
        if read_incidents(root / stage / "inputs.jsonl") != expected:
            raise ValueError("Final worker input changed")
    warmup = next(
        i
        for i in read_incidents(project / "data/frozen/v1/train.jsonl")
        if i.id == lock["warmup_id"]
    )
    if read_incidents(root / "warmup.jsonl") != [warmup]:
        raise ValueError("Final train warmup changed")
    return lock


def run(project, output, lock_path, worker=subprocess.run):
    output = output.resolve()
    lock = prepare(project, output, lock_path)
    base = [sys.executable, "-m", "logmind.phase2_final_worker", "--root", str(output)]
    summary = {
        "confirmation": {},
        "benchmark": {},
        "lock_sha256": sha((output / "lock.json").read_bytes()),
    }
    try:
        for arm in ARMS:
            worker(base + ["--mode", "confirmation", "--arm", arm], check=True)
            directory = output / "confirmation" / arm
            metrics, review = evaluate_files(
                output / "confirmation/inputs.jsonl", directory / "records.jsonl"
            )
            save(directory / "metrics.json", metrics)
            (directory / "review-sample.jsonl").write_text(
                "".join(json.dumps(r) + "\n" for r in review)
            )
            summary["confirmation"][arm] = metrics
            save(output / "summary.json", summary)
        cold = {a: [] for a in ARMS}
        cold_root = output / "benchmark/cold"
        cold_root.mkdir()
        count = 0
        for rep in (1, 2, 3):
            for index, case in enumerate(lock["benchmark_ids"]):
                order = ARMS if (index + rep) % 2 else tuple(reversed(ARMS))
                for arm in order:
                    path = cold_root / f"{rep}-{case}-{arm}.json"
                    save(
                        output / "progress.json",
                        {"status": "running", "stage": "cold", "completed": count, "total": 48},
                    )
                    worker(
                        base
                        + [
                            "--mode",
                            "cold",
                            "--arm",
                            arm,
                            "--incident-id",
                            case,
                            "--repetition",
                            str(rep),
                            "--output",
                            str(path),
                        ],
                        check=True,
                    )
                    cold[arm].extend(json.loads(path.read_bytes())["results"])
                    count += 1
        for arm in ARMS:
            worker(base + ["--mode", "warm", "--arm", arm], check=True)
            warm = json.loads((output / "benchmark" / arm / "results.json").read_bytes())["results"]
            summary["benchmark"][arm] = {"cold": summarize(cold[arm]), "warm": summarize(warm)}
        save(output / "summary.json", summary)
        save(output / "progress.json", {"status": "complete"})
        return summary
    except (Exception, KeyboardInterrupt) as exc:
        previous = json.loads((output / "progress.json").read_bytes())
        save(output / "progress.json", {**previous, "status": "failed", "error": str(exc)})
        raise
