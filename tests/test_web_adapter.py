"""Serving must reject a changed selected checkpoint before constructing a model."""

import hashlib

import pytest

from logmind.web import adapter


def test_adapter_verification_rejects_changed_tensor(tmp_path, monkeypatch):
    root = tmp_path / adapter.ADAPTER
    root.mkdir(parents=True)
    tensor = b"original adapter"
    (root / "adapter_model.safetensors").write_bytes(tensor)
    index = f"{hashlib.sha256(tensor).hexdigest()}  adapter_model.safetensors\n".encode()
    (root / "SHA256SUMS").write_bytes(index)
    monkeypatch.setattr(adapter, "INVENTORY", hashlib.sha256(index).hexdigest())
    monkeypatch.setattr(adapter, "TENSOR", hashlib.sha256(tensor).hexdigest())
    assert adapter.provenance(tmp_path, verify=True)["epoch"] == 2
    (root / "adapter_model.safetensors").write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum differs"):
        adapter.load(None, tmp_path)


def test_missing_adapter_is_unavailable(tmp_path):
    assert adapter.availability(tmp_path)["state"] == "unavailable"
