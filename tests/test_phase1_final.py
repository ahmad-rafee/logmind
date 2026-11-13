import json
from pathlib import Path

import pytest

from logmind import phase1_final, phase1_final_worker, phase1_runtime
from logmind.evaluation import parse_response
from logmind.jsonl import read_incidents
from logmind.phase1 import sha
from logmind.phase1_prompts import presentation_input

PROJECT = Path(__file__).resolve().parents[1]


def test_lock_is_validation_selected_and_includes_long_benchmark_context(tmp_path):
    path = tmp_path / "lock.json"
    lock = phase1_final.create_lock(PROJECT, path)
    assert lock["candidate"] == "selected-v2-zero-shot-v1"
    assert lock["prior_test_visibility"]
    assert phase1_final.verify_lock(PROJECT, path) == lock
    inputs = read_incidents(PROJECT / "data/frozen/v1/test.jsonl")
    subset = phase1_final.benchmark_subset(inputs)
    assert len(subset) == len({i.id for i in subset}) == 8
    assert {i.category for i in subset} == {i.category for i in inputs}
    longest = max(
        inputs, key=lambda i: (len(json.dumps(i.to_prompt_input().model_dump()).encode()), i.id)
    )
    assert longest.id in lock["benchmark_incident_ids"]
    with pytest.raises(ValueError, match="already exists"):
        phase1_final.create_lock(PROJECT, path)
    bad = tmp_path / "bad-lock.json"
    lock["source_sha256"]["context_selection.py"] = "0" * 64
    bad.write_text(json.dumps(lock))
    with pytest.raises(ValueError, match="Source changed"):
        phase1_final.prepare_final(PROJECT, tmp_path / "must-not-exist", bad)
    assert not (tmp_path / "must-not-exist").exists()


def test_preparation_protects_existing_and_sealed_paths(tmp_path):
    path = tmp_path / "lock.json"
    phase1_final.create_lock(PROJECT, path)
    existing = tmp_path / "existing"
    existing.mkdir()
    (existing / "keep").write_text("preserve")
    with pytest.raises(ValueError, match="new final"):
        phase1_final.prepare_final(PROJECT, existing, path)
    assert (existing / "keep").read_text() == "preserve"
    with pytest.raises(ValueError, match="inside data"):
        phase1_final.prepare_final(PROJECT, PROJECT / "data/frozen/v1/never-write", path)


def test_all_final_workers_and_orchestrator_keep_full_n_hashes_and_repetitions(
    tmp_path, monkeypatch
):
    calls = []

    class FakeModel:
        environment = {"runtime": "fake-no-inference"}

        def __init__(self, config):
            self.config = config

        def predict(self, visible, run, arm, reset_peak_memory=True):
            actual, _ = presentation_input(visible, arm)
            calls.append((run.environment["scope"], arm, reset_peak_memory))
            return parse_response("not JSON", actual, run, 0.1), {
                "incident_id": visible.incident_id,
                "input_tokens": 10,
                "output_tokens": 2,
                "elapsed_seconds": 0.1,
                "generated_tokens_per_second": 20.0,
                "peak_rss_bytes": 100,
                "process_lifetime_peak_rss_bytes": 200,
                "gpu_peak_allocated_bytes": 300,
                "gpu_peak_reserved_bytes": 400,
                "inference_error": None,
            }

    monkeypatch.setattr(phase1_runtime, "PresentationModel", FakeModel)

    def worker(args, check):
        assert check is True
        monkeypatch.setattr("sys.argv", ["worker", *args[3:]])
        phase1_final_worker.main()

    lock = tmp_path / "lock.json"
    phase1_final.create_lock(PROJECT, lock)
    output = tmp_path / "final"
    result = phase1_final.run_final(PROJECT, output, lock, worker=worker)
    assert json.loads((output / "progress.json").read_text())["status"] == "complete"
    assert sum(scope == "confirmation" for scope, _, _ in calls) == 100
    assert sum(scope == "cold" for scope, _, _ in calls) == 48
    assert sum(scope == "warm" for scope, _, _ in calls) == 48
    assert all(reset is (scope != "cold") for scope, _, reset in calls)
    assert sum(scope == "discarded-train-warmup" for scope, _, _ in calls) == 4
    for arm in phase1_final.ARMS:
        assert result["confirmation"][arm]["n"] == result["confirmation"][arm]["responses"] == 50
        assert result["confirmation"][arm]["accuracy"] == 0
        assert result["confirmation"][arm]["reviewed_hallucination_rate"] is None
        for mode in ("cold", "warm"):
            assert result["benchmark"][arm][mode]["n_measurements"] == 24
            assert result["benchmark"][arm][mode]["valid_outputs"] == 0
        root = output / "confirmation" / arm
        rows = [json.loads(line) for line in (root / "records.jsonl").read_text().splitlines()]
        assert all(
            r["run"]["dataset_sha256"] == sha((root / "inputs.jsonl").read_bytes()) for r in rows
        )
        warmup = json.loads((root / "discarded-warmup.json").read_text())
        assert warmup["record"]["run"]["dataset_sha256"] == sha(
            (root / "discarded-warmup-input.jsonl").read_bytes()
        )
    for path in (output / "benchmark/cold").glob("*.json"):
        data = json.loads(path.read_text())
        m = data["results"][0]["measurement"]
        assert m["peak_rss_bytes"] == 200
        assert m["prediction_elapsed_seconds"] == 0.1


def test_worker_rejects_changed_input_before_loading_model(tmp_path, monkeypatch):
    lock = tmp_path / "lock.json"
    phase1_final.create_lock(PROJECT, lock)
    output = tmp_path / "run"
    phase1_final.prepare_final(PROJECT, output, lock)
    path = output / "confirmation/inputs.jsonl"
    rows = path.read_text().splitlines()
    item = json.loads(rows[0])
    item["observations"][0]["text"] += " altered"
    rows[0] = json.dumps(item)
    path.write_text("\n".join(rows) + "\n")
    monkeypatch.setattr("sys.argv", ["worker", "--root", str(output), "--mode", "confirmation"])
    with pytest.raises(ValueError, match="Original worker inputs differ"):
        phase1_final_worker.main()


def test_failed_worker_preserves_locked_artifacts(tmp_path):
    lock = tmp_path / "lock.json"
    phase1_final.create_lock(PROJECT, lock)

    def fail(*args, **kwargs):
        raise RuntimeError("setup failed")

    output = tmp_path / "failure"
    with pytest.raises(RuntimeError, match="setup failed"):
        phase1_final.run_final(PROJECT, output, lock, worker=fail)
    assert (output / "lock.json").read_bytes() == lock.read_bytes()
    assert json.loads((output / "progress.json").read_text())["status"] == "failed"


def test_real_adapter_forwards_cold_peak_flag_and_restores_tokenizer(incident):
    from types import SimpleNamespace

    from logmind.local_model import read_config
    from logmind.model_pipeline import model_run_manifest

    run = model_run_manifest(
        read_config(PROJECT / "experiments/configs/qwen3-1.7b-zero-shot-v1.json"),
        SimpleNamespace(environment={}),
        "a" * 64,
        "test",
    )
    original = object()

    def predict(visible, run, reset_peak_memory=True):
        assert reset_peak_memory is False
        return parse_response("not JSON", visible, run, 0.1), {"output_tokens": 2}

    adapter = phase1_runtime.PresentationModel.__new__(phase1_runtime.PresentationModel)
    adapter.base = SimpleNamespace(tokenizer=original, predict=predict)
    record, measurement = adapter.predict(
        incident.to_prompt_input(), run, "zero-shot-v1", reset_peak_memory=False
    )
    assert adapter.base.tokenizer is original
    assert record.raw_response == "not JSON"
    assert measurement["elapsed_seconds"] == 0.1
