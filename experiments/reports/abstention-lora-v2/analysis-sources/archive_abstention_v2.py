"""Seal a completed v2 evidence archive, excluding model tensors from Git artifacts."""

import argparse
import json
import shutil
from pathlib import Path

from logmind.abstention_training import verify_prepared
from logmind.phase1 import sha
from logmind.phase1_final import inventory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("experiments/runs/abstention-lora-v2"))
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Archive output must be new")
    root = args.root.resolve()
    if json.loads((root / "progress.json").read_bytes())["status"] != "complete":
        parser.error("Only a completed experiment can be sealed")
    project = verify_prepared(root)
    selection = json.loads((root / "selection.json").read_bytes())
    analysis = json.loads(args.analysis.read_bytes())
    if analysis["selection_sha256"] != sha((root / "selection.json").read_bytes()):
        parser.error("Analysis belongs to a different selected run")
    retained = []
    for path in sorted((root / "checkpoints").glob("epoch-*/adapter_model.safetensors")):
        retained.append(
            {
                "path": str(path.relative_to(project)),
                "bytes": path.stat().st_size,
                "sha256": sha(path.read_bytes()),
                "selected": path.parent.name == f"epoch-{selection['selected_epoch']}",
            }
        )
    if len(retained) != 3:
        parser.error("All three local checkpoint tensors must remain retained")
    shutil.copytree(root, args.output, ignore=shutil.ignore_patterns("*.safetensors"))
    # README is required by packaging, but is not an executed/model input file.
    shutil.copyfile(project / "README.md", args.output / "reproduction/README.md")
    shutil.copyfile(args.analysis, args.output / "analysis.json")
    code = args.output / "analysis-sources"
    code.mkdir()
    for name in ("report_abstention_v2.py", "archive_abstention_v2.py"):
        shutil.copyfile(Path(__file__).with_name(name), code / name)
    old = project / "experiments/runs/phase2-final-v1/adapter"
    shutil.copytree(
        old,
        args.output / "original-adapter-metadata",
        ignore=shutil.ignore_patterns("*.safetensors"),
    )
    (args.output / "adapter-retention.json").write_text(
        json.dumps(
            {
                "new_checkpoint_tensors": retained,
                "original_adapter_tensor": {
                    "path": "experiments/runs/phase2-final-v1/adapter/adapter_model.safetensors",
                    "sha256": sha((old / "adapter_model.safetensors").read_bytes()),
                    "bytes": (old / "adapter_model.safetensors").stat().st_size,
                },
                "note": "Tensors are retained locally outside Git, not bundled in this archive.",
            },
            indent=2,
        )
        + "\n"
    )
    (args.output / "README.md").write_text("""# Abstention LoRA v2 evidence archive

This sealed archive preserves raw validation/test predictions, telemetry, category
metrics, separate application checks, validation-only checkpoint selection,
training traces, complete source/input snapshots, execution locks, and CPU
analysis. It contains no new Qwen model weights and no live workplace snapshots.
The three local new adapter tensors and original control tensor are identified
in adapter-retention.json. A Git clone alone does not contain these tensors.

The original dataset is synthetic, with shared families and related views.
Authoring/review saw test gold; this is not blinded or independent production
validation. Read the captured training protocol before interpreting metrics.
Application checks do not replace model predictions in the primary scores.

Do not execute/install Python inside this sealed directory: caches would change
its inventory. Reproduce only from a writable copy. The exact locked source,
dependency, and data tree is in reproduction/. Restore its paths into a writable
checkout containing exactly the captured source modules (avoid overlaying extra
modules from a newer checkout), copy the archived run into its experiments/runs/, and
restore the original adapter directory using original-adapter-metadata/ plus
the retained tensor at its recorded path. Restore any new checkpoint tensors
needed for adapter verification/inference using adapter-retention.json.
Nested checkpoint SHA256SUMS include tensors deliberately excluded from Git;
they validate after restoration, not directly inside the sealed metadata copies.

In the writable run copy, relocate request.json's project path to the restored
checkout; retain its input hashes, lock bytes, and all model records unchanged.
Install the captured dependencies and use analysis-sources/report_abstention_v2.py
with --root pointing to the writable run and a new --output. It recomputes metrics
and selection evidence without loading model weights. Lock verification checks
the retained original adapter hash, so its tensor must be restored even for this
CPU audit. Base Hugging Face weights are needed only for actual model inference.
The archive and original run remain unchanged by this reproduction.
""")
    files = sorted(p for p in args.output.rglob("*") if p.is_file())
    (args.output / "SHA256SUMS").write_text(
        "".join(f"{sha(p.read_bytes())}  {p.relative_to(args.output).as_posix()}\n" for p in files)
    )
    pin = sha((args.output / "SHA256SUMS").read_bytes())
    inventory(args.output, pin)
    print(
        json.dumps({"inventory_sha256": pin, "entries": len(files), "retained_tensors": retained})
    )


if __name__ == "__main__":
    main()
