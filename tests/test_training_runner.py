import json
import subprocess
from pathlib import Path

import pytest

from logmind import training_runner as runner
from logmind.evaluation import parse_response
from logmind.jsonl import read_incidents, write_jsonl
from logmind.phase1 import save, sha
from logmind.pipeline import evaluate_files
from logmind.schemas import RunManifest
from logmind.training_plan import SETTINGS

PROJECT = Path(__file__).resolve().parents[1]


@pytest.fixture
def execution(tmp_path, monkeypatch, request, historical_training_project):
    monkeypatch.setattr(request.module, "PROJECT", historical_training_project)
    monkeypatch.setattr(runner, "__file__", str(PROJECT / "src/logmind/training_runner.py"))
    monkeypatch.setattr(runner, "runtime_versions", lambda: {"scope": "fake_orchestration_test"})
    lock = tmp_path / "execution.json"
    runner.create_execution_lock(PROJECT, lock)
    return lock


def test_lock_and_worker_input_tampering_fail_before_model_loading(
    tmp_path, monkeypatch, execution
):
    lock = json.loads(execution.read_text())
    assert runner.verify_execution_lock(PROJECT, execution) == lock
    with pytest.raises(ValueError, match="Output must be new"):
        runner.create_execution_lock(PROJECT, execution)
    lock["files"]["src/logmind/training_runtime.py"] = "0" * 64
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(lock))
    with pytest.raises(ValueError, match="Execution source/configuration changed"):
        runner.prepare_training(PROJECT, tmp_path / "not-created", bad)
    assert not (tmp_path / "not-created").exists()
    output = runner.prepare_training(PROJECT, tmp_path / "prepared", execution)
    assert runner.verify_prepared(output)[0] == PROJECT
    (output / "validation.jsonl").write_text((output / "train.jsonl").read_text())
    monkeypatch.setattr("sys.argv", ["worker", "train-validation", str(output)])
    with pytest.raises(ValueError, match="Worker split input changed"):
        runner.main()
    assert not (output / "train-validation.started").exists()
    monkeypatch.setattr("sys.argv", ["worker", "test", str(output)])
    with pytest.raises(ValueError, match="only base-validation or train-validation"):
        runner.main()
    for relative in ("data/no-write", "src/no-write", "experiments/reports/no-write"):
        with pytest.raises(ValueError, match="inside data, source or published reports"):
            runner.prepare_training(PROJECT, PROJECT / relative, execution)


def fake_validation(output, arm, checkpoint):
    directory = output / "validation" / arm
    directory.mkdir(parents=True)
    run = RunManifest(
        run_id=f"fake-{arm}",
        backend_id="fake-no-inference",
        revision="fake",
        tokenizer_revision=None,
        prompt_version="zero-shot-v1",
        decoding_settings={},
        seed=42,
        dataset_sha256=sha((output / "validation.jsonl").read_bytes()),
        environment={
            "checkpoint": checkpoint,
            "execution_lock_sha256": sha((output / "execution-lock.json").read_bytes()),
        },
    )
    records = [
        parse_response("not JSON", i.to_prompt_input(), run, 0.1)
        for i in read_incidents(output / "validation.jsonl")
    ]
    write_jsonl(directory / "records.jsonl", records)
    metrics, _ = evaluate_files(output / "validation.jsonl", directory / "records.jsonl")
    save(directory / "metrics.json", metrics)


def test_full_orchestration_selects_only_validation_keeps_all_n_and_rejects_bad_checkpoint(
    tmp_path, execution
):
    stages = []

    def fake_worker(args, check):
        assert check is True
        mode, output = args[-2], Path(args[-1])
        stages.append(mode)
        if mode == "base-validation":
            fake_validation(output, "base", None)
            return
        items = []
        for epoch in (1, 2, 3):
            directory = output / "checkpoints" / f"epoch-{epoch}"
            directory.mkdir(parents=True)
            save(
                directory / "manifest.json",
                {
                    "epoch": epoch,
                    "optimizer_steps": epoch * 13,
                    "execution_lock_sha256": sha((output / "execution-lock.json").read_bytes()),
                    "scientific_plan_sha256": runner.PLAN_PIN,
                    "targets_sha256": sha((output / "targets.jsonl").read_bytes()),
                },
            )
            save(
                directory / "adapter_config.json",
                {
                    "r": 8,
                    "lora_alpha": 16,
                    "lora_dropout": 0.05,
                    "bias": "none",
                    "task_type": "CAUSAL_LM",
                    "target_modules": SETTINGS["target_modules"],
                    "base_model_name_or_path": "Qwen/Qwen3-1.7B",
                    "revision": "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e",
                },
            )
            (directory / "adapter_model.safetensors").write_bytes(b"fake-not-a-real-adapter")
            (directory / "SHA256SUMS").write_text(
                "".join(
                    f"{sha(p.read_bytes())}  {p.name}\n"
                    for p in sorted(directory.iterdir())
                    if p.name != "SHA256SUMS"
                )
            )
            item = {
                "epoch": epoch,
                "inventory_sha256": sha((directory / "SHA256SUMS").read_bytes()),
            }
            items.append(item)
            fake_validation(output, f"epoch-{epoch}", item)
        save(output / "checkpoints.json", items)
        save(
            output / "train-validation-progress.json",
            {"status": "complete", "optimizer_steps": 39, "microbatches": [None] * 150},
        )

    output = tmp_path / "run"
    decision = runner.run_training(PROJECT, output, execution, worker=fake_worker)
    assert stages == ["base-validation", "train-validation"]
    assert decision["selected_epoch"] == 1
    assert decision["test_inference_performed"] is False
    assert all(m["n"] == 50 and m["correct"] == 0 for m in decision["validation_metrics"].values())
    assert decision["base_validation_metrics"]["n"] == 50
    assert not (output / "test.jsonl").exists()
    assert json.loads((output / "progress.json").read_text())["status"] == "complete"
    (output / "checkpoints/epoch-1/adapter_model.safetensors").write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum differs"):
        runner.finalize_validation(output)


def test_failed_worker_preserves_progress_and_refuses_resume(tmp_path, execution):
    def fail(args, check):
        output = Path(args[-1])
        (output / "partial-evidence.txt").write_text("preserve failure")
        raise subprocess.CalledProcessError(1, args)

    output = tmp_path / "failed"
    with pytest.raises(subprocess.CalledProcessError):
        runner.run_training(PROJECT, output, execution, worker=fail)
    assert (output / "partial-evidence.txt").read_text() == "preserve failure"
    progress = json.loads((output / "progress.json").read_text())
    assert progress["status"] == "failed" and progress["resume_supported"] is False
    with pytest.raises(ValueError, match="Output must be new"):
        runner.run_training(PROJECT, output, execution, worker=fail)


def test_worker_claim_is_exclusive_and_prevents_reentry(tmp_path, monkeypatch, execution):
    output = runner.prepare_training(PROJECT, tmp_path / "claimed", execution)
    calls = []
    monkeypatch.setattr("logmind.training_worker.execute", lambda *args: calls.append(args[-1]))
    monkeypatch.setattr("sys.argv", ["worker", "base-validation", str(output)])
    runner.main()
    assert calls == ["base-validation"]
    with pytest.raises(FileExistsError):
        runner.main()
