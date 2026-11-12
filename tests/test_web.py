"""Optional HTTP boundary checks; the core-only test suite does not need FastAPI."""

import json
import shutil
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from logmind.web.app import create_app  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client():
    with TestClient(create_app(ROOT), base_url="http://127.0.0.1") as client:
        yield client


def test_shell_and_optional_runtime_status(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Your evidence workspace." in response.text
    assert client.get("/assets/workbench.js").status_code == 200
    assert client.get("/assets/workbench.css").status_code == 200
    assert client.get("/assets/incidents.js").status_code == 200
    assert client.get("/assets/incidents.css").status_code == 200
    assert "script-src 'self'" in response.headers["content-security-policy"]
    status = client.get("/api/status").json()
    assert status["rules"] == "available"
    assert "not checked" in status["model_readiness"]
    assert "torch" in status["model_packages"]


def test_counts_require_verified_dataset_and_no_gold_is_exposed(client):
    response = client.get("/api/dataset")
    assert response.status_code == 200
    dataset = response.json()
    assert dataset["verified"]
    assert dataset["counts"] == {
        "incidents": 150,
        "scenarios": 42,
        "splits": {"train": 50, "validation": 50, "test": 50},
    }
    assert "root_cause" not in response.text
    assert "expected_actions" not in response.text


@pytest.mark.parametrize("tampered", [False, True])
def test_missing_or_changed_dataset_never_returns_verified_counts(tmp_path, tampered):
    if tampered:
        target = tmp_path / "data/frozen/v1"
        shutil.copytree(ROOT / "data/frozen/v1", target)
        with (target / "train.jsonl").open("a") as stream:
            stream.write("\n")
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as client:
        dataset = client.get("/api/dataset").json()
        assert dataset["verified"] is False
        assert dataset["counts"] is None
        assert dataset["error"]
        assert client.get("/api/incidents").status_code == 503
        assert client.get("/").status_code == 200


def test_local_host_boundary_and_static_directory_boundary(client):
    assert client.get("/api/status", headers={"Host": "untrusted.example"}).status_code == 400
    assert client.get("/assets/..%2F..%2Fschemas.py").status_code == 404
    assert client.get("/data/frozen/v1/test.jsonl").status_code == 404


def test_browser_defaults_to_validation_and_filters_without_revealing_gold(client):
    response = client.get("/api/incidents")
    collection = response.json()
    assert collection["split"] == "validation"
    assert len(collection["items"]) == collection["total"] == 50
    assert all(item["split"] == "validation" for item in collection["items"])
    assert all("category" not in item for item in collection["items"])
    assert "root_cause" not in response.text
    assert '"evidence":' not in response.text
    assert len(client.get("/api/incidents?scenario=image-04").json()["items"]) == 4
    assert len(client.get("/api/incidents?category=image_pull_failure").json()["items"]) == 8
    filtered = client.get("/api/incidents?scenario=image-04&variant=long").json()["items"]
    assert len(filtered) == 1
    assert filtered[0]["variant_tags"] == ["long"]
    assert client.get("/api/incidents?scenario=does-not-exist").json()["items"] == []
    assert client.get("/api/incidents?split=test").json()["split"] == "test"
    assert client.get("/api/incidents?split=other").status_code == 422
    assert client.get("/api/incidents?category=invented").status_code == 422


def test_frozen_evidence_and_gold_are_separate_resources(client):
    incident_id = client.get("/api/incidents?scenario=image-04&variant=baseline").json()["items"][
        0
    ]["id"]
    detail = client.get(f"/api/incidents/{incident_id}").json()
    assert set(detail) == {"context", "input"}
    assert set(detail["input"]) == {"incident_id", "observations"}
    assert detail["input"]["incident_id"] == incident_id
    assert all(
        set(item) == {"id", "kind", "text", "details"} for item in detail["input"]["observations"]
    )
    evaluation = client.get(f"/api/incidents/{incident_id}/gold").json()["evaluation"]
    assert set(evaluation) == {"category", "root_cause", "evidence", "expected_actions"}
    assert evaluation["category"] == "image_pull_failure"
    assert client.get(f"/api/incidents/{incident_id}?split=train").status_code == 404
    assert client.get("/api/incidents/unknown/gold").status_code == 404


@pytest.mark.parametrize("pretty", [False, True])
def test_labeled_import_preserves_evidence_and_separates_gold(client, incident, pretty):
    payload = json.dumps(incident.model_dump(), indent=2 if pretty else None)
    response = client.post("/api/import/validate", content=payload)
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["input"] == incident.to_prompt_input().model_dump()
    assert "category" not in item["input"]
    assert item["evaluation"]["category"] == incident.category
    assert item["context"]["id"] == incident.id


def test_evidence_only_import_has_no_manufactured_labels(client, incident):
    visible = incident.to_prompt_input()
    response = client.post("/api/import/validate?contract=input", content=visible.model_dump_json())
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["input"] == visible.model_dump()
    assert item["evaluation"] is None
    assert item["context"]["split"] is None


def test_unicode_log_separators_are_not_counted_as_jsonl_records(client, incident):
    visible = incident.to_prompt_input().model_dump()
    visible["observations"][0]["text"] = "line\u2028" * 250
    response = client.post(
        "/api/import/validate?contract=input", content=json.dumps(visible, ensure_ascii=False)
    )
    assert response.status_code == 200
    assert response.json()["items"][0]["input"] == visible


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ("", "at least one"),
        ("[]", "not an array"),
        ("null", "not an array"),
        ('{"id":"incomplete"}', "observations"),
        ('{"broken":', "import:1:"),
        (b"\xff", "utf-8"),
    ],
)
def test_import_reports_actionable_errors(client, payload, message):
    response = client.post("/api/import/validate", content=payload)
    assert response.status_code == 422
    assert message in response.json()["detail"]
    assert "/tmp/" not in response.json()["detail"]


def test_import_checks_physical_lines_identity_and_split_isolation(client, incident):
    line = incident.model_dump_json()
    for payload, expected in [
        (line + "\n\n" + line, "import:2: blank"),
        (line + "\n" + line, "import:2: duplicate incident ID"),
        (line + '\n{"id":"broken"}', "import:2:"),
    ]:
        response = client.post("/api/import/validate", content=payload)
        assert response.status_code == 422
        assert expected in response.json()["detail"]
    other = incident.model_copy(update={"id": "different", "split": "validation"})
    response = client.post("/api/import/validate", content=line + "\n" + other.model_dump_json())
    assert response.status_code == 422
    assert "scenario crosses splits" in response.json()["detail"]


def test_import_reuses_strict_reference_and_observation_validation(client, incident):
    labeled = incident.model_dump()
    labeled["evidence"][0]["observation_id"] = "nonexistent"
    response = client.post("/api/import/validate", content=json.dumps(labeled))
    assert response.status_code == 422
    assert "Unknown gold evidence ID" in response.json()["detail"]
    visible = incident.to_prompt_input().model_dump()
    visible["observations"] *= 2
    response = client.post("/api/import/validate?contract=input", content=json.dumps(visible))
    assert response.status_code == 422
    assert "Observation IDs must be unique" in response.json()["detail"]
    visible = incident.to_prompt_input().model_dump()
    visible["category"] = incident.category
    response = client.post("/api/import/validate?contract=input", content=json.dumps(visible))
    assert response.status_code == 422
    assert "Extra inputs are not permitted" in response.json()["detail"]
    line = incident.to_prompt_input().model_dump_json()
    response = client.post("/api/import/validate?contract=input", content=line + "\n" + line)
    assert response.status_code == 422
    assert "import:2: duplicate" in response.json()["detail"]


def test_import_limits_are_enforced_even_without_content_length(client, incident):
    response = client.post("/api/import/validate", content=iter([b"x" * 600_000] * 2))
    assert response.status_code == 413
    assert "1 MiB" in response.json()["detail"]
    response = client.post(
        "/api/import/validate", content=(incident.model_dump_json() + "\n") * 201
    )
    assert response.status_code == 422
    assert "200-record" in response.json()["detail"]


def test_cross_origin_import_is_rejected_and_local_import_is_allowed(client, incident):
    response = client.post(
        "/api/import/validate",
        content=incident.model_dump_json(),
        headers={"Origin": "https://example.com"},
    )
    assert response.status_code == 403
    response = client.post(
        "/api/import/validate",
        content=incident.model_dump_json(),
        headers={"Origin": "http://127.0.0.1"},
    )
    assert response.status_code == 200


def test_import_is_usable_without_a_frozen_dataset(tmp_path, incident):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as client:
        assert (
            client.post("/api/import/validate", content=incident.model_dump_json()).status_code
            == 200
        )
        assert list(tmp_path.iterdir()) == []
