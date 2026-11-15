"""Read-only commands, explicit target selection, and incomplete snapshot behavior."""

import copy
import json

import pytest

from logmind.schemas import PromptInput
from logmind.web.cluster import Cluster, SnapshotRequest, redact


@pytest.fixture
def collector(tmp_path, monkeypatch):
    config = tmp_path / "config"
    config.touch()
    cluster = Cluster(config, "showcase")
    pod = {
        "metadata": {"name": "api", "uid": "pod-uid"},
        "spec": {"containers": [{"name": "api", "env": [{"value": "PRIVATE_ENV"}]}]},
        "status": {
            "phase": "Running",
            "containerStatuses": [
                {
                    "name": "api",
                    "restartCount": 3,
                    "ready": True,
                    "containerID": "runtime:123",
                    "state": {"running": {"startedAt": "2026-11-15T10:00:00Z"}},
                    "lastState": {"terminated": {"reason": "OOMKilled", "exitCode": 137}},
                }
            ],
        },
    }
    calls = []

    def read(args):
        calls.append(args)
        if args[:2] == ["get", "pod"]:
            return json.dumps(pod)
        if args[:2] == ["get", "events"]:
            return json.dumps({"items": [{"reason": "Failed", "message": "token=private-value"}]})
        if args[0] == "logs":
            return "password=private-password\nAuthorization: Bearer private-bearer"
        raise AssertionError(args)

    monkeypatch.setattr(cluster, "_read", read)
    return cluster, pod, calls


def test_snapshot_projects_evidence_and_excludes_configuration(collector):
    cluster, _, calls = collector
    result = cluster.snapshot(SnapshotRequest(namespace="app", pod="api", container="api"))
    visible = PromptInput.model_validate(result["input"])
    text = visible.model_dump_json()
    assert "PRIVATE_ENV" not in text
    assert "private-value" not in text
    assert all(args[0] == "get" for args in calls)
    assert visible.observations[2].details["historical"] is True
    assert visible.observations[2].details["attempt"] != 3
    assert any("Logs were not requested" in warning for warning in result["warnings"])


def test_logs_are_explicit_bounded_and_redacted(collector):
    cluster, _, calls = collector
    result = cluster.snapshot(
        SnapshotRequest(
            namespace="app",
            pod="api",
            container="api",
            include_logs=True,
        )
    )
    assert "private-password" not in json.dumps(result)
    assert "private-bearer" not in json.dumps(result)
    command = next(args for args in calls if args[0] == "logs")
    assert "--tail=80" in command and "--limit-bytes=16000" in command
    assert "--previous" not in command


def test_unknown_container_is_rejected(collector):
    cluster, _, calls = collector
    with pytest.raises(ValueError, match="belonging"):
        cluster.snapshot(SnapshotRequest(namespace="app", pod="api", container="wrong"))
    assert len(calls) == 1


def test_restart_during_capture_rejected(collector, monkeypatch):
    cluster, pod, _ = collector
    original = cluster._read
    reads = 0

    def read(args):
        nonlocal reads
        if args[:2] == ["get", "pod"]:
            reads += 1
            if reads == 2:
                changed = copy.deepcopy(pod)
                changed["status"]["containerStatuses"][0]["restartCount"] += 1
                return json.dumps(changed)
        return original(args)

    monkeypatch.setattr(cluster, "_read", read)
    with pytest.raises(ValueError, match="changed during capture"):
        cluster.snapshot(SnapshotRequest(namespace="app", pod="api", container="api"))


def test_missing_events_and_logs_are_explicit(collector, monkeypatch):
    cluster, _, _ = collector
    original = cluster._read

    def read(args):
        if args[:2] == ["get", "events"] or args[0] == "logs":
            raise ValueError("access denied")
        return original(args)

    monkeypatch.setattr(cluster, "_read", read)
    result = cluster.snapshot(
        SnapshotRequest(
            namespace="app",
            pod="api",
            container="api",
            include_logs=True,
        )
    )
    assert sum("unavailable" in warning for warning in result["warnings"]) == 2


@pytest.mark.parametrize("name", ["--all-namespaces", "../secrets", "api;whoami", ""])
def test_resource_names_are_not_commands(name):
    with pytest.raises(ValueError):
        SnapshotRequest(namespace=name, pod="api", container="api")


def test_redact_credentials():
    for text in ['{"password":"abc"}', "token=abc", "Bearer abc", "https://user:abc@host"]:
        assert "abc" not in redact(text)


def test_cluster_disabled_without_startup_opt_in(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from logmind.web.app import create_app

    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as client:
        assert not client.get("/api/cluster/status").json()["enabled"]
        assert client.get("/api/cluster/pods?namespace=app").status_code == 503
        result = client.post(
            "/api/cluster/snapshot",
            json={
                "namespace": "app",
                "pod": "api",
                "container": "api",
            },
        )
        assert result.status_code == 503


def test_kubectl_process_is_bounded_and_error_details_stay_private(tmp_path, monkeypatch):
    import subprocess

    config = tmp_path / "config"
    config.touch()
    cluster = Cluster(config, "showcase")
    observed = []

    def run(args, **kwargs):
        observed.append((args, kwargs))
        kwargs["stderr"].write(b"PRIVATE_AUTH_DETAIL")
        return subprocess.CompletedProcess(args, 1)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(ValueError, match="check access") as error:
        cluster.pods("app")
    assert "PRIVATE_AUTH_DETAIL" not in str(error.value)
    args, kwargs = observed[0]
    assert "--request-timeout=10s" in args
    assert kwargs["timeout"] == 15
    assert kwargs.get("shell", False) is False
