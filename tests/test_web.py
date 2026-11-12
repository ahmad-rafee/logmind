"""Optional HTTP boundary checks; the core-only test suite does not need FastAPI."""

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
        assert client.get("/").status_code == 200


def test_local_host_boundary_and_static_directory_boundary(client):
    assert client.get("/api/status", headers={"Host": "untrusted.example"}).status_code == 400
    assert client.get("/assets/..%2F..%2Fschemas.py").status_code == 404
    assert client.get("/data/frozen/v1/test.jsonl").status_code == 404
