"""Locked Phase 1 confirmation and paired repeated benchmarks; development stays separate."""

import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from logmind.benchmark import summarize
from logmind.context_selection import select_context
from logmind.freezing import verify_frozen
from logmind.jsonl import read_incidents, write_jsonl
from logmind.phase1 import audit_input, evaluation_incident, save, sha
from logmind.phase1_prompts import selector_config
from logmind.pipeline import evaluate_files

ARMS = ("zero-shot-v1", "selected-v2-zero-shot-v1")
DATA_PIN = "c60c7ebcdbcee390c571627dc1e2b444eb380e6197f64304eb42bc3d17b04d87"
MODEL_PIN = "63f3140f1dfdff742c21abd2baa2b304d3dc9259140953372284a9c63dd50040"
VALIDATION_PIN = "0b9cd052aa2a5ecc1091ed61e1493f4080d0cbde0423ec81385839d839753f81"


def inventory(root, pin):
    index = (root / "SHA256SUMS").read_bytes()
    if sha(index) != pin:
        raise ValueError("Archive inventory differs from published pin")
    expected = {}
    for line in index.decode().splitlines():
        digest, name = line.split("  ", 1)
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or name in expected:
            raise ValueError("Unsafe archive inventory")
        expected[name] = digest
    actual = {
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and p != root / "SHA256SUMS"
    }
    if actual != set(expected):
        raise ValueError("Archive inventory differs")
    for name, digest in expected.items():
        if sha((root / name).read_bytes()) != digest:
            raise ValueError(f"Archive checksum differs: {name}")


def benchmark_subset(incidents):
    chosen = [
        min(
            (i for i in incidents if i.category == category),
            key=lambda i: sha(f"42:{i.id}".encode()),
        )
        for category in sorted({i.category for i in incidents})
    ]
    longest = max(
        incidents, key=lambda i: (len(json.dumps(i.to_prompt_input().model_dump()).encode()), i.id)
    )
    if longest.id not in {i.id for i in chosen}:
        chosen.append(longest)
    return chosen


def create_lock(project: Path, output: Path):
    if output.exists():
        raise ValueError("Lock already exists; do not replace a locked experiment")
    if output.resolve().is_relative_to(
        (project / "data").resolve()
    ) or output.resolve().is_relative_to((project / "experiments/reports").resolve()):
        raise ValueError("Lock cannot overwrite data or reports")
    archive = project / "experiments/reports/phase1-context-v2-validation"
    inventory(archive, VALIDATION_PIN)
    validation = json.loads((archive / "comparison.json").read_bytes())
    candidate = ARMS[1]
    scores = {arm: entry["metrics"]["accuracy"] for arm, entry in validation["variants"].items()}
    if scores[candidate] != max(scores.values()):
        raise ValueError("The predeclared candidate is not the validation accuracy leader")
    dataset = project / "data/frozen/v1"
    verify_frozen(dataset, DATA_PIN)
    model = project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    if sha(model.read_bytes()) != MODEL_PIN:
        raise ValueError("Model configuration differs")
    # Candidate and comparison are fixed above, before selecting benchmark inputs.
    incidents = read_incidents(dataset / "test.jsonl")
    lock = {
        "experiment_id": "phase1-final-v1",
        "status": "locked_before_new_test_inference",
        "locked_at": datetime.now(UTC).isoformat(),
        "client_date": "2026-11-14",
        "arms": list(ARMS),
        "candidate": candidate,
        "reference": ARMS[0],
        "selection_basis": (
            "Highest full-denominator validation accuracy (38% vs 34% reference); validity "
            "37/50 vs 36/50; sampled unsupported claims 3/13 each. Small correlated development "
            "result, not established improvement."
        ),
        "validation_archive_sha256": VALIDATION_PIN,
        "dataset_manifest_sha256": DATA_PIN,
        "test_sha256": sha((dataset / "test.jsonl").read_bytes()),
        "model_config_sha256": MODEL_PIN,
        "benchmark_incident_ids": [i.id for i in benchmark_subset(incidents)],
        "benchmark_policy": (
            "One seed-42 hash-min case per category plus longest serialized original "
            "PromptInput if absent; selection uses inputs/labels only, never predictions. "
            "Report long cases separately."
        ),
        "repetitions": 3,
        "confirmation_order": "alternate_per_incident",
        "cold_order": "alternate_arm_per_incident_and_repetition",
        "warm_order": "alternate_arm_per_incident_and_repetition",
        "warmup": "one_discarded_longest_train_input_per_arm",
        "cold_policy": (
            "Fresh Python/model per case/arm/repetition; worker entry through first prediction "
            "includes imports/load; interpreter startup and downloads excluded, OS file cache "
            "not flushed. Process-lifetime RSS and load-inclusive CUDA allocation peaks."
        ),
        "warm_policy": (
            "One shared loaded model, one train warmup per arm, three complete repetitions; "
            "selection included. RSS sampled; CUDA allocator peaks; no parallel inference."
        ),
        "prior_test_visibility": (
            "Phase 0 reports/reviews and UI already exposed this test split. Confirmation is "
            "not a new blind holdout. No tuning or policy changes after this lock."
        ),
        "source_sha256": {
            p.name: sha(p.read_bytes()) for p in sorted((project / "src/logmind").glob("*.py"))
        },
        "dependency_sha256": {
            name: sha((project / name).read_bytes())
            for name in ("pyproject.toml", "uv.lock", ".python-version")
        },
        "review_protocol_sha256": sha((project / "experiments/REVIEW_PROTOCOL.md").read_bytes()),
        "final_protocol_sha256": sha(
            (project / "experiments/PHASE1_FINAL_PROTOCOL.md").read_bytes()
        ),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    save(output, lock)
    return lock


def verify_lock(project, path):
    lock = json.loads(path.read_bytes())
    if (
        lock["experiment_id"] != "phase1-final-v1"
        or lock["status"] != "locked_before_new_test_inference"
        or lock["arms"] != list(ARMS)
        or lock["candidate"] != ARMS[1]
        or lock["repetitions"] != 3
    ):
        raise ValueError("Unknown final configuration")
    if (
        lock["dataset_manifest_sha256"] != DATA_PIN
        or lock["model_config_sha256"] != MODEL_PIN
        or lock["validation_archive_sha256"] != VALIDATION_PIN
    ):
        raise ValueError("Release/configuration pins differ")
    sources = {p.name: sha(p.read_bytes()) for p in (project / "src/logmind").glob("*.py")}
    if sources != lock["source_sha256"]:
        raise ValueError("Source changed after final lock")
    for name, digest in lock["dependency_sha256"].items():
        if sha((project / name).read_bytes()) != digest:
            raise ValueError(f"Dependencies changed after lock: {name}")
    if (
        sha((project / "experiments/REVIEW_PROTOCOL.md").read_bytes())
        != lock["review_protocol_sha256"]
    ):
        raise ValueError("Review protocol changed after lock")
    if (
        sha((project / "experiments/PHASE1_FINAL_PROTOCOL.md").read_bytes())
        != lock["final_protocol_sha256"]
    ):
        raise ValueError("Final protocol changed after lock")
    verify_frozen(project / "data/frozen/v1", DATA_PIN)
    if sha((project / "data/frozen/v1/test.jsonl").read_bytes()) != lock["test_sha256"]:
        raise ValueError("Confirmation input differs")
    if (
        sha((project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json").read_bytes())
        != MODEL_PIN
    ):
        raise ValueError("Model configuration differs")
    return lock


def prepare_final(project, output, lock_path):
    if output.exists():
        raise ValueError("Choose a new final output directory")
    if output.resolve().is_relative_to(
        (project / "data").resolve()
    ) or output.resolve().is_relative_to((project / "experiments/reports").resolve()):
        raise ValueError("Output cannot be inside data or published reports")
    lock = verify_lock(project, lock_path)
    incidents = read_incidents(project / "data/frozen/v1/test.jsonl")
    if [i.id for i in benchmark_subset(incidents)] != lock["benchmark_incident_ids"]:
        raise ValueError("Benchmark subset differs from lock")
    output.mkdir(parents=True)
    (output / "lock.json").write_bytes(lock_path.read_bytes())
    (output / "protocol.md").write_bytes(
        (project / "experiments/PHASE1_FINAL_PROTOCOL.md").read_bytes()
    )
    (output / "model-config.json").write_bytes(
        (project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json").read_bytes()
    )
    (output / "source").mkdir()
    for name in lock["source_sha256"]:
        (output / "source" / name).write_bytes((project / "src/logmind" / name).read_bytes())
    for stage, items in [("confirmation", incidents), ("benchmark", benchmark_subset(incidents))]:
        root = output / stage
        root.mkdir()
        write_jsonl(root / "inputs.jsonl", items)
        for arm in ARMS:
            path = root / arm
            path.mkdir()
            write_jsonl(path / "inputs.jsonl", [evaluation_incident(i, arm) for i in items])
            save(path / "retention-audit.json", [audit_input(i, arm) for i in items])
            if arm.startswith("selected-"):
                write_jsonl(
                    path / "selection.jsonl",
                    [select_context(i.to_prompt_input(), selector_config(arm)) for i in items],
                )
    train = read_incidents(project / "data/frozen/v1/train.jsonl")
    warmup = max(train, key=lambda i: len(json.dumps(i.to_prompt_input().model_dump())))
    write_jsonl(output / "warmup-input.jsonl", [warmup])
    save(
        output / "progress.json",
        {
            "status": "prepared_before_inference",
            "confirmation_n": len(incidents),
            "benchmark_n": len(lock["benchmark_incident_ids"]),
        },
    )
    return lock


def run_final(project, output, lock_path, worker=None):
    lock = prepare_final(project, output, lock_path)
    worker = worker or subprocess.run
    base = [sys.executable, "-m", "logmind.phase1_final_worker", "--root", str(output.resolve())]
    try:
        save(output / "progress.json", {"status": "running", "stage": "confirmation"})
        worker(base + ["--mode", "confirmation"], check=True)
        summary = {
            "lock_sha256": sha((output / "lock.json").read_bytes()),
            "confirmation": {},
            "benchmark": {},
        }
        for arm in ARMS:
            path = output / "confirmation" / arm
            metrics, sample = evaluate_files(path / "inputs.jsonl", path / "records.jsonl")
            save(path / "metrics.json", metrics)
            (path / "review-sample.jsonl").write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in sample)
            )
            summary["confirmation"][arm] = metrics
        inputs = lock["benchmark_incident_ids"]
        cold = {a: [] for a in ARMS}
        cold_root = output / "benchmark/cold"
        cold_root.mkdir()
        total = len(inputs) * len(ARMS) * 3
        completed = 0
        for repetition in range(1, 4):
            for index, identifier in enumerate(inputs):
                order = ARMS if (index + repetition) % 2 else tuple(reversed(ARMS))
                for arm in order:
                    path = cold_root / f"{repetition}-{identifier}-{arm}.json"
                    save(
                        output / "progress.json",
                        {
                            "status": "running",
                            "stage": "benchmark-cold",
                            "completed": completed,
                            "total": total,
                        },
                    )
                    worker(
                        base
                        + [
                            "--mode",
                            "cold",
                            "--arm",
                            arm,
                            "--incident-id",
                            identifier,
                            "--repetition",
                            str(repetition),
                            "--output",
                            str(path.resolve()),
                        ],
                        check=True,
                    )
                    data = json.loads(path.read_bytes())
                    cold[arm].extend(data["results"])
                    completed += 1
                    print(f"Final cold {completed}/{total}: {arm}; {identifier}", flush=True)
        save(output / "progress.json", {"status": "running", "stage": "benchmark-warm"})
        worker(base + ["--mode", "warm"], check=True)
        for arm in ARMS:
            warm = json.loads((output / "benchmark" / arm / "results.json").read_bytes())
            summary["benchmark"][arm] = {
                "cold": summarize(cold[arm]),
                "warm": summarize(warm["results"]),
            }
        save(output / "summary.json", summary)
        save(output / "progress.json", {"status": "complete"})
        return summary
    except (Exception, KeyboardInterrupt) as error:
        progress = json.loads((output / "progress.json").read_bytes())
        progress.update(status="failed", error=str(error))
        save(output / "progress.json", progress)
        raise
