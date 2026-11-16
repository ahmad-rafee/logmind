"""Serving the v2 adapter must validate its selected identity before loading weights."""

import json
from pathlib import Path

import pytest

from logmind.phase1 import sha
from logmind.web import abstention_adapter as adapter


def test_missing_v2_artifact_is_unavailable(tmp_path):
    assert adapter.availability(tmp_path)["state"] == "unavailable"


def test_changed_v2_tensor_fails_before_model_load(tmp_path, monkeypatch):
    root = tmp_path / adapter.DIRECTORY
    root.mkdir(parents=True)
    manifest = {
        "epoch": adapter.EPOCH,
        "execution_lock_sha256": adapter.EXECUTION,
        "dataset_manifest_sha256": adapter.DATASET,
    }
    (root / "manifest.json").write_text(json.dumps(manifest))
    original = b"approved selected tensor"
    (root / "adapter_model.safetensors").write_bytes(original)
    index = "".join(f"{sha(p.read_bytes())}  {p.name}\n" for p in sorted(root.iterdir()))
    (root / "SHA256SUMS").write_text(index)
    monkeypatch.setattr(adapter, "INVENTORY", sha(index.encode()))
    monkeypatch.setattr(adapter, "TENSOR", sha(original))
    assert adapter.provenance(tmp_path, verify=True)["epoch"] == 3
    (root / "adapter_model.safetensors").write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum differs"):
        adapter.load(None, tmp_path)


def test_selected_artifact_matches_published_pin():
    project = Path(__file__).resolve().parents[1]
    if not (project / adapter.DIRECTORY).exists():
        pytest.skip("Local retained serving mirror is optional in Git clones")
    metadata = adapter.provenance(project, verify=True)
    assert metadata["tensor_sha256"] == adapter.TENSOR
    assert metadata["experiment"] == "abstention-lora-v2"
