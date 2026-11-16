"""Selected research adapter, verified before any model weights are loaded."""

import hashlib
import importlib.metadata
from pathlib import Path

ADAPTER = Path("experiments/runs/phase2-final-v1/adapter")
INVENTORY = "5117cfb6892993c45e5a48da7b253b6cd8588b0c9dd6454e67cafa51b50f0a49"
TENSOR = "983d82627e6170508f48430508e6cce5534a8d18452aea4075c90f16195fe125"


def provenance(project: Path, *, verify: bool = False) -> dict:
    root = project / ADAPTER
    index = (root / "SHA256SUMS").read_bytes()
    if hashlib.sha256(index).hexdigest() != INVENTORY:
        raise ValueError("Selected adapter inventory differs from published pin")
    if verify:
        for line in index.decode().splitlines():
            digest, name = line.split("  ", 1)
            if Path(name).name != name:
                raise ValueError("Unsafe adapter inventory")
            if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Adapter checksum differs: {name}")
        if hashlib.sha256((root / "adapter_model.safetensors").read_bytes()).hexdigest() != TENSOR:
            raise ValueError("Selected adapter tensor differs")
    return {"epoch": 2, "inventory_sha256": INVENTORY, "tensor_sha256": TENSOR}


def availability(project: Path) -> dict:
    try:
        importlib.metadata.version("peft")
        metadata = provenance(project)
        if not (project / ADAPTER / "adapter_model.safetensors").is_file():
            raise ValueError("Selected adapter tensor is missing")
        return {
            "state": "ready_to_load",
            "message": "Epoch 2; checksums verified on load.",
            "adapter": metadata,
        }
    except (OSError, ValueError, importlib.metadata.PackageNotFoundError) as error:
        return {"state": "unavailable", "message": str(error)}


def load(config, project: Path):
    metadata = provenance(project, verify=True)
    import torch
    from peft import PeftModel

    from logmind.local_model import LocalModel

    runtime = LocalModel(config)
    runtime.model = PeftModel.from_pretrained(
        runtime.model,
        project / ADAPTER,
        is_trainable=False,
        local_files_only=True,
        autocast_adapter_dtype=True,
    ).eval()
    parameters = [p for n, p in runtime.model.named_parameters() if "lora_" in n]
    if not parameters or any(p.dtype != torch.float32 for p in parameters):
        raise ValueError("Selected adapter must retain FP32 precision")
    runtime.model.requires_grad_(False)
    return runtime, metadata
