"""Exercise the real worker boundary, persistent exports, and cancellation."""

import hashlib
import json
import sys
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from logmind.schemas import PredictionRecord  # noqa: E402
from logmind.web import jobs  # noqa: E402
from logmind.web.app import create_app  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def wait_until(check, timeout=12):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        value = check()
        if value:
            return value
        sleep(0.02)
    pytest.fail("Timed out waiting for worker checkpoint")


def completed(client, identifier):
    def poll():
        job = client.get(f"/api/diagnosis/jobs/{identifier}").json()
        return job if job["status"] in jobs.TERMINAL else None

    return wait_until(poll)


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as client:
        yield client


def payload(incident, backend="rules"):
    return {"backend": backend, "inputs": [incident.to_prompt_input().model_dump()]}


def test_real_rules_worker_saves_provenance_inputs_and_exact_authoritative_records(
    client, incident
):
    response = client.post("/api/diagnosis/jobs", json=payload(incident))
    assert response.status_code == 202
    job = completed(client, response.json()["id"])
    assert job["status"] == "completed"
    assert job["completed"] == job["requested"] == 1
    record = PredictionRecord.model_validate(job["records"][0])
    assert record.prediction.category == "missing_config"
    assert not record.reference_errors
    assert record.run.run_id == job["id"]
    assert record.run.environment["mode"] == "web_interactive"
    assert job["telemetry"][0]["input_tokens"] is None
    prefix = f"/api/diagnosis/jobs/{job['id']}/export/"
    inputs = client.get(prefix + "inputs.jsonl").content
    assert record.run.dataset_sha256 == hashlib.sha256(inputs).hexdigest()
    assert set(json.loads(inputs)) == {"incident_id", "observations"}
    records = client.get(prefix + "records.jsonl")
    assert records.status_code == 200
    assert "attachment" in records.headers["content-disposition"]
    assert json.loads(records.content) == record.model_dump()
    assert (
        json.loads(client.get(prefix + "predictions-valid-only.jsonl").content)
        == record.prediction.model_dump()
    )
    assert json.loads(client.get(prefix + "run.json").content) == record.run.model_dump()
    assessment = job["evidence_assessments"][0]
    assert job["assessment_origin"] == "current_application_check"
    assert (
        assessment["record_sha256"] == hashlib.sha256(record.model_dump_json().encode()).hexdigest()
    )
    assert json.loads(client.get(prefix + "assessments.jsonl").content) == assessment
    assert client.get(prefix + "source-sha256.json").status_code == 200
    assert client.get(prefix + "config.json").status_code == 404
    assert client.get(prefix + "secret.txt").status_code == 404
    assert client.get("/api/diagnosis/jobs/not-a-uuid").status_code == 404
    assert client.get(f"/api/diagnosis/jobs/{uuid4()}").status_code == 404
    assert client.post(f"/api/diagnosis/jobs/{job['id']}/cancel").json()["status"] == "completed"
    assert client.get("/api/diagnosis/status").json()["active_id"] is None


def test_new_runs_do_not_overwrite_and_history_survives_restart(client, incident, tmp_path):
    first = completed(
        client, client.post("/api/diagnosis/jobs", json=payload(incident)).json()["id"]
    )
    second = completed(
        client, client.post("/api/diagnosis/jobs", json=payload(incident)).json()["id"]
    )
    assert first["id"] != second["id"]
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as restarted:
        assert len(restarted.get("/api/diagnosis/jobs").json()["items"]) == 2
        assert (
            restarted.get(f"/api/diagnosis/jobs/{first['id']}").json()["records"]
            == first["records"]
        )


def test_gold_extra_fields_duplicates_and_bad_backends_are_rejected(client, incident):
    body = payload(incident)
    body["inputs"][0]["category"] = incident.category
    assert client.post("/api/diagnosis/jobs", json=body).status_code == 422
    body = payload(incident)
    body["inputs"] *= 2
    assert client.post("/api/diagnosis/jobs", json=body).status_code == 422
    assert client.post("/api/diagnosis/jobs", json=payload(incident, "hybrid")).status_code == 422
    assert (
        client.post("/api/diagnosis/jobs", json={"backend": "rules", "inputs": []}).status_code
        == 422
    )
    assert client.post("/api/diagnosis/jobs", content=b"x" * (1024 * 1024 + 1)).status_code == 413
    assert (
        client.post(
            "/api/diagnosis/jobs",
            json=payload(incident),
            headers={"Origin": "https://other.example"},
        ).status_code
        == 403
    )
    assert client.get("/api/diagnosis/jobs").json()["items"] == []


def test_model_config_failure_is_a_saved_failure_without_rules_fallback(client, incident):
    job = client.post("/api/diagnosis/jobs", json=payload(incident, "model")).json()
    assert job["backend"] == "model"
    assert job["status"] == "failed"
    assert job["error"]
    assert job["records"] == []
    assert job["inputs"][0]["incident_id"] == incident.id
    assert client.get("/api/diagnosis/status").json()["model"]["state"] == "unavailable"


def test_changed_model_config_is_rejected_before_inference(client, incident, tmp_path):
    path = tmp_path / "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    path.parent.mkdir(parents=True)
    path.write_text("{}")
    job = client.post("/api/diagnosis/jobs", json=payload(incident, "model")).json()
    assert job["status"] == "failed"
    assert "published Phase 0 pin" in job["error"]
    assert job["records"] == []


def replace_worker(monkeypatch, source):
    original = jobs.subprocess.Popen

    def launch(command, **kwargs):
        return original([sys.executable, "-c", source, command[-1]], **kwargs)

    monkeypatch.setattr(jobs.subprocess, "Popen", launch)


@pytest.fixture
def slow_second_input(monkeypatch):
    replace_worker(
        monkeypatch,
        """
import sys, time
from pathlib import Path
from logmind.web import worker
original = worker.rules.predict
calls = 0
def delayed(visible):
    global calls
    calls += 1
    if calls == 2:
        (Path(sys.argv[1]) / 'second-started').touch()
        time.sleep(60)
    return original(visible)
worker.rules.predict = delayed
worker.run(Path(sys.argv[1]))
""",
    )


def start_partial(client, incident, tmp_path):
    body = payload(incident)
    other = incident.to_prompt_input().model_dump()
    other["incident_id"] = "second-input"
    body["inputs"].append(other)
    job = client.post("/api/diagnosis/jobs", json=body).json()
    wait_until(lambda: (tmp_path / "experiments/runs/web" / job["id"] / "second-started").exists())
    return job["id"]


def test_cancellation_retains_completed_records_and_lock_prevents_overlap(
    client, incident, tmp_path, slow_second_input
):
    identifier = start_partial(client, incident, tmp_path)
    assert client.get("/api/status").status_code == 200  # UI remains responsive.
    assert client.post("/api/diagnosis/jobs", json=payload(incident)).status_code == 409
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as other:
        assert other.get("/api/diagnosis/status").json()["active_id"] == identifier
        assert other.post("/api/diagnosis/jobs", json=payload(incident)).status_code == 409
        assert other.post(f"/api/diagnosis/jobs/{identifier}/cancel").status_code == 409
    assert client.post(f"/api/diagnosis/jobs/{identifier}/cancel").status_code == 200
    job = completed(client, identifier)
    assert job["status"] == "cancelled"
    assert job["completed"] == 1
    assert job["requested"] == 2
    assert (
        len(client.get(f"/api/diagnosis/jobs/{identifier}/export/records.jsonl").text.splitlines())
        == 1
    )
    assert client.get("/api/diagnosis/status").json()["active_id"] is None


def test_shutdown_stops_worker_without_deleting_completed_records(
    incident, tmp_path, slow_second_input
):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as client:
        identifier = start_partial(client, incident, tmp_path)
        process = client.app.state.jobs.process
    assert process.poll() is not None
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as restarted:
        job = restarted.get(f"/api/diagnosis/jobs/{identifier}").json()
        assert job["status"] == "cancelled"
        assert job["completed"] == 1


def test_invalid_output_preserves_raw_record_and_valid_only_export_is_empty(
    client, incident, monkeypatch
):
    replace_worker(
        monkeypatch,
        """
import sys
from pathlib import Path
from types import SimpleNamespace
from logmind.web import worker
worker.rules.predict = lambda visible: SimpleNamespace(model_dump_json=lambda: '```json\\n{}\\n```')
worker.run(Path(sys.argv[1]))
""",
    )
    job = completed(client, client.post("/api/diagnosis/jobs", json=payload(incident)).json()["id"])
    assert job["status"] == "completed"
    assert job["records"][0]["prediction"] is None
    assert job["records"][0]["parse_errors"]
    assert job["records"][0]["raw_response"].startswith("```json")
    assert (
        client.get(f"/api/diagnosis/jobs/{job['id']}/export/predictions-valid-only.jsonl").content
        == b""
    )


def test_rules_abstention_is_preserved_as_a_valid_result(client):
    body = {
        "backend": "rules",
        "inputs": [
            {
                "incident_id": "unknown",
                "observations": [
                    {"id": "log-1", "kind": "log", "text": "Application ready", "details": {}}
                ],
            }
        ],
    }
    job = completed(client, client.post("/api/diagnosis/jobs", json=body).json()["id"])
    record = job["records"][0]
    assert record["prediction"]["category"] == "insufficient_evidence"
    assert not (record["parse_errors"] or record["schema_errors"] or record["reference_errors"])


def add_model_config(tmp_path):
    target = tmp_path / "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((ROOT / "experiments/configs/qwen3-1.7b-zero-shot-v1.json").read_bytes())


def test_model_loading_failure_retains_error_and_never_invokes_rules(
    client, incident, tmp_path, monkeypatch
):
    add_model_config(tmp_path)
    replace_worker(
        monkeypatch,
        """
import runpy
from logmind import local_model
class Unavailable:
    def __init__(self, config):
        raise ValueError('CUDA unavailable during loading (test)')
local_model.LocalModel = Unavailable
runpy.run_module('logmind.web.worker', run_name='__main__')
""",
    )
    job = completed(
        client, client.post("/api/diagnosis/jobs", json=payload(incident, "model")).json()["id"]
    )
    assert job["status"] == "failed"
    assert "CUDA unavailable during loading" in job["error"]
    assert job["records"] == []
    assert job["backend"] == "model"
    assert "config.json" in job["exports"]


def test_inference_failure_keeps_authoritative_failed_record(
    client, incident, tmp_path, monkeypatch
):
    add_model_config(tmp_path)
    replace_worker(
        monkeypatch,
        """
import runpy
from logmind import local_model
from logmind.evaluation import parse_response
class FailedInference:
    def __init__(self, config):
        self.config, self.environment = config, {}
    def predict(self, visible, manifest):
        record = parse_response('', visible, manifest, 0.01)
        record.parse_errors.append('Inference failure: simulated OOM')
        return record, {'incident_id': visible.incident_id, 'inference_error': 'simulated OOM'}
local_model.LocalModel = FailedInference
runpy.run_module('logmind.web.worker', run_name='__main__')
""",
    )
    job = completed(
        client, client.post("/api/diagnosis/jobs", json=payload(incident, "model")).json()["id"]
    )
    assert job["status"] == "failed"
    assert "simulated OOM" in job["error"]
    assert job["records"][0]["run"]["backend_id"].startswith("transformers/")
    assert job["records"][0]["prediction"] is None
    assert job["telemetry"][0]["inference_error"] == "simulated OOM"
    assert client.get(f"/api/diagnosis/jobs/{job['id']}/export/records.jsonl").status_code == 200


def test_nonexistent_citation_is_retained_but_excluded_from_valid_export(
    client, incident, monkeypatch
):
    replace_worker(
        monkeypatch,
        """
import runpy
from logmind import rules
original = rules.predict
def missing(visible):
    prediction = original(visible)
    prediction.evidence_ids = ['nonexistent-id']
    return prediction
rules.predict = missing
runpy.run_module('logmind.web.worker', run_name='__main__')
""",
    )
    job = completed(client, client.post("/api/diagnosis/jobs", json=payload(incident)).json()["id"])
    assert job["status"] == "completed"
    assert job["records"][0]["reference_errors"]
    assert job["records"][0]["prediction"]["evidence_ids"] == ["nonexistent-id"]
    assert (
        client.get(f"/api/diagnosis/jobs/{job['id']}/export/predictions-valid-only.jsonl").content
        == b""
    )


def test_cancel_escalates_if_worker_ignores_termination(client, incident, tmp_path, monkeypatch):
    replace_worker(
        monkeypatch,
        """
import signal, sys, time
from pathlib import Path
signal.signal(signal.SIGTERM, signal.SIG_IGN)
(Path(sys.argv[1]) / 'ignore-term-ready').touch()
time.sleep(60)
""",
    )
    identifier = client.post("/api/diagnosis/jobs", json=payload(incident)).json()["id"]
    wait_until(
        lambda: (tmp_path / "experiments/runs/web" / identifier / "ignore-term-ready").exists()
    )
    client.post(f"/api/diagnosis/jobs/{identifier}/cancel")
    assert completed(client, identifier)["status"] == "cancelled"
    assert client.get("/api/diagnosis/status").json()["active_id"] is None


@pytest.mark.parametrize("missing_shard", [False, True])
def test_availability_checks_all_cached_weight_shards_without_loading_model(
    tmp_path, monkeypatch, missing_shard
):
    from types import SimpleNamespace

    add_model_config(tmp_path)
    monkeypatch.setattr(jobs.importlib.metadata, "version", lambda name: "test-version")
    files = {}
    for name in (
        "config.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "model.safetensors.index.json",
        "one.safetensors",
        "two.safetensors",
    ):
        path = tmp_path / name
        path.write_text(
            '{"weight_map":{"a":"one.safetensors","b":"two.safetensors"}}'
            if name.endswith("index.json")
            else "{}"
        )
        files[name] = str(path)
    if missing_shard:
        files.pop("two.safetensors")
    monkeypatch.setitem(
        sys.modules,
        "huggingface_hub",
        SimpleNamespace(try_to_load_from_cache=lambda model, name, revision: files.get(name)),
    )
    status = jobs.model_availability(tmp_path)
    assert status["state"] == ("not_cached" if missing_shard else "ready_to_load")


def test_restart_marks_orphaned_job_interrupted_and_preserves_records(client, incident, tmp_path):
    original = completed(
        client, client.post("/api/diagnosis/jobs", json=payload(incident)).json()["id"]
    )
    directory = tmp_path / "experiments/runs/web" / original["id"]
    metadata = jobs.read_object(directory / "job.json")
    metadata.update(status="starting", finished_at=None)
    jobs.atomic_json(directory / "job.json", metadata)
    (directory / "progress.json").unlink()
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as restarted:
        recovered = restarted.get(f"/api/diagnosis/jobs/{original['id']}").json()
        assert recovered["status"] == "interrupted"
        assert recovered["finished_at"]
        assert recovered["records"] == original["records"]


def test_structured_job_has_separate_config_and_no_fallback(
    client, incident, tmp_path, monkeypatch
):
    add_model_config(tmp_path)
    replace_worker(monkeypatch, "raise SystemExit(1)")
    job = completed(
        client,
        client.post("/api/diagnosis/jobs", json=payload(incident, "lora-json")).json()["id"],
    )
    assert job["backend"] == "lora-json"
    assert job["status"] == "failed"
    assert job["records"] == []
    exported = client.get(f"/api/diagnosis/jobs/{job['id']}/export/config.json").json()
    original = json.loads(jobs.pinned_config(tmp_path))
    assert exported == {**original, "max_new_tokens": 2048}
    assert original["max_new_tokens"] == 512


def test_saved_model_claim_gets_separate_assessment_without_record_mutation(client, tmp_path):
    from logmind.evaluation import parse_response
    from logmind.schemas import Prediction, PromptInput

    visible = PromptInput(
        incident_id="live-running",
        observations=[
            {
                "id": "target",
                "kind": "metadata",
                "text": "Selected api attempt 0.",
                "details": {"namespace": "demo", "pod": "api", "container": "api", "attempt": 0},
            },
            {
                "id": "status",
                "kind": "status",
                "text": json.dumps({"phase": "Running", "ready": True, "state": {"running": {}}}),
                "details": {"namespace": "demo", "pod": "api", "container": "api", "attempt": 0},
            },
        ],
    )
    job = completed(
        client,
        client.post(
            "/api/diagnosis/jobs",
            json={
                "backend": "rules",
                "inputs": [visible.model_dump()],
            },
        ).json()["id"],
    )
    old = PredictionRecord.model_validate(job["records"][0])
    proposal = Prediction(
        incident_id=visible.incident_id,
        category="container_crash",
        root_cause="The container exited.",
        explanation="Invented crash.",
        evidence_ids=["target"],
        recommended_checks=[],
        uncertain=False,
    )
    record = parse_response(proposal.model_dump_json(), visible, old.run, 0)
    directory = tmp_path / "experiments/runs/web" / job["id"]
    path = directory / "records.jsonl"
    path.write_text(record.model_dump_json() + "\n")
    (directory / "assessments.jsonl").unlink()  # Simulate a historical unscreened result.
    before = path.read_bytes()
    result = client.get(f"/api/diagnosis/jobs/{job['id']}").json()
    assert result["records"][0]["prediction"]["category"] == "container_crash"
    assert result["evidence_assessments"][0]["status"] == "unsupported"
    assert "Running" in result["evidence_assessments"][0]["reasons"][0]
    assert path.read_bytes() == before
    assert not (directory / "assessments.jsonl").exists()
