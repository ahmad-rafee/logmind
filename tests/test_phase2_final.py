import json
from pathlib import Path

import pytest

from logmind import phase2_final as final
from logmind import phase2_final_worker as worker
from logmind.evaluation import parse_response

PROJECT = Path(__file__).resolve().parents[1]


@pytest.fixture
def locked(tmp_path, monkeypatch, request, historical_training_project):
    pytest.importorskip("peft")
    monkeypatch.setattr(request.module, "PROJECT", historical_training_project)
    monkeypatch.setattr(worker, "__file__", str(PROJECT / "src/logmind/phase2_final_worker.py"))
    path = tmp_path / "lock.json"
    final.create_lock(PROJECT, path)
    return path


def test_lock_binds_actual_selected_adapter_and_rejects_source_input_and_tensor_tampering(
    tmp_path, monkeypatch, locked
):
    lock, _ = final.verify_lock(PROJECT, locked)
    assert lock["selected_epoch"] == 2
    assert len(lock["benchmark_ids"]) == 8
    assert lock["warm_order"].endswith("pretest_amendment")
    with pytest.raises(ValueError, match="must be new"):
        final.create_lock(PROJECT, locked)
    output = tmp_path / "prepared"
    final.prepare(PROJECT, output, locked)
    (output / "confirmation/inputs.jsonl").write_text(
        (output / "benchmark/inputs.jsonl").read_text()
    )
    calls = []
    monkeypatch.setattr(worker, "load_model", lambda *args: calls.append(args))
    monkeypatch.setattr(
        "sys.argv", ["worker", "--root", str(output), "--mode", "confirmation", "--arm", "lora-v1"]
    )
    with pytest.raises(ValueError, match="worker input changed"):
        worker.main()
    assert not calls
    output2 = tmp_path / "tensor"
    final.prepare(PROJECT, output2, locked)
    (output2 / "adapter/adapter_model.safetensors").write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum differs"):
        final.verify_prepared(PROJECT, output2)
    lock["files"]["src/logmind/phase2_final_worker.py"] = "0" * 64
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(lock))
    with pytest.raises(ValueError, match="execution source changed"):
        final.verify_lock(PROJECT, bad)


def test_all_quality_and_cold_warm_modes_keep_full_n_and_fixed_repetitions(
    tmp_path, monkeypatch, locked
):
    calls = []

    class Fake:
        environment = {"scope": "fake_no_inference"}

        def __init__(self, config):
            self.config = config

        def predict(self, incident, run, reset_peak_memory=True):
            calls.append((run.environment["scope"], run.environment["arm"], reset_peak_memory))
            return parse_response("not JSON", incident, run, 0.1), {
                "incident_id": incident.incident_id,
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

    monkeypatch.setattr(worker, "load_model", lambda config, *_: Fake(config))
    modes = []

    def dispatch(args, check):
        assert check
        modes.append(args[args.index("--mode") + 1])
        monkeypatch.setattr("sys.argv", ["worker", *args[3:]])
        worker.main()

    output = tmp_path / "final"
    result = final.run(PROJECT, output, locked, worker=dispatch)
    assert (
        modes.count("confirmation") == 2 and modes.count("cold") == 48 and modes.count("warm") == 2
    )
    assert len(calls) == 100 + 48 + 48 + 4
    assert sum(scope == "cold" and not reset for scope, _, reset in calls) == 48
    for arm in final.ARMS:
        assert result["confirmation"][arm]["n"] == result["confirmation"][arm]["responses"] == 50
        assert result["confirmation"][arm]["accuracy"] == 0
        assert result["benchmark"][arm]["cold"]["n_measurements"] == 24
        assert result["benchmark"][arm]["warm"]["n_measurements"] == 24
    assert json.loads((output / "progress.json").read_text())["status"] == "complete"
