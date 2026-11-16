"""Selected abstention-v2 adapter; serving remains distinct from scientific evaluation."""

import importlib.metadata
import json
from pathlib import Path

from logmind.phase1 import sha
from logmind.phase1_final import inventory

DIRECTORY = Path("experiments/runs/abstention-lora-v2/selected-adapter")
EPOCH = 3
INVENTORY = "df5d5ab48bca85d4f41bf17890154baefce9abb971057369ecebcd59328201d2"
TENSOR = "e6654f577dc7568450beff73b4d537306ff718cf0ad398fdd3324481255e53a1"
EXECUTION = "58973a0411b0ce5ca2167a5ea5133e9adf3e66d7a44ec0ac018b1b49bc5277c6"
DATASET = "845ca768633402dca615a866d2148c620da75687d2260100cbab5e5773768b27"


def provenance(project: Path, *, verify=False):
    root = project / DIRECTORY
    if sha((root / "SHA256SUMS").read_bytes()) != INVENTORY:
        raise ValueError("Selected v2 adapter inventory differs")
    manifest = json.loads((root / "manifest.json").read_bytes())
    if (
        manifest["epoch"] != EPOCH
        or manifest["execution_lock_sha256"] != EXECUTION
        or manifest["dataset_manifest_sha256"] != DATASET
    ):
        raise ValueError("Selected v2 training provenance differs")
    if verify:
        inventory(root, INVENTORY)
        if sha((root / "adapter_model.safetensors").read_bytes()) != TENSOR:
            raise ValueError("Selected v2 adapter tensor differs")
    return {
        "experiment": "abstention-lora-v2",
        "epoch": EPOCH,
        "inventory_sha256": INVENTORY,
        "tensor_sha256": TENSOR,
        "execution_lock_sha256": EXECUTION,
        "dataset_manifest_sha256": DATASET,
    }


def availability(project: Path):
    try:
        importlib.metadata.version("peft")
        metadata = provenance(project)
        if not (project / DIRECTORY / "adapter_model.safetensors").is_file():
            raise ValueError("Selected v2 adapter tensor is missing")
        return {
            "state": "ready_to_load",
            "message": f"Abstention v2 epoch {EPOCH}; verified on load.",
            "adapter": metadata,
        }
    except (OSError, ValueError, KeyError, importlib.metadata.PackageNotFoundError) as error:
        return {"state": "unavailable", "message": str(error)}


def load(config, project: Path):
    metadata = provenance(project, verify=True)
    root = project / DIRECTORY
    adapter_config = json.loads((root / "adapter_config.json").read_bytes())
    if (
        adapter_config["revision"] != config.revision
        or adapter_config["base_model_name_or_path"] != config.model_id
    ):
        raise ValueError("V2 adapter and base configuration differ")
    import torch
    from peft import PeftModel

    from logmind.local_model import LocalModel

    runtime = LocalModel(config)
    runtime.model = PeftModel.from_pretrained(
        runtime.model, root, is_trainable=False, local_files_only=True, autocast_adapter_dtype=True
    ).eval()
    parameters = [p for n, p in runtime.model.named_parameters() if "lora_" in n]
    if not parameters or any(p.dtype != torch.float32 for p in parameters):
        raise ValueError("V2 adapter inference must retain FP32 precision")
    runtime.model.requires_grad_(False)
    return runtime, metadata
