"""Optional CUDA execution; train/validation and hash-locked test stages stay separate."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from logmind.abstention_training import (
    DATA_PIN,
    encode,
    save,
    summarize,
    verify_checkpoint,
    verify_prepared,
)
from logmind.jsonl import read_incidents
from logmind.local_model import LocalModel, read_config
from logmind.model_pipeline import model_run_manifest
from logmind.phase1 import sha
from logmind.phase1_final import inventory
from logmind.pipeline import evaluate_files
from logmind.training_runtime import (
    adapter_parameters,
    add_adapter,
    epoch_groups,
    make_optimizer,
    save_checkpoint,
    train_group,
    validation_mode,
)
from logmind.training_worker import atomic_records
from logmind.web.evidence_check import assess


def predict(runtime, root, split, arm, checkpoint=None):
    inputs = root / f"{split}.jsonl"
    directory = root / split / arm
    directory.mkdir(parents=True, exist_ok=False)
    incidents = read_incidents(inputs)
    if len(incidents) != 36 or any(i.split != split for i in incidents):
        raise ValueError("Evaluation requires the full locked split")
    run = model_run_manifest(runtime.config, runtime, sha(inputs.read_bytes()), split)
    run.run_id = f"abstention-v2-{split}-{arm}-{sha((root / 'lock.json').read_bytes())[:12]}"
    run.environment.update(
        arm=arm,
        experiment="abstention-lora-v2",
        checkpoint=checkpoint,
        execution_lock_sha256=sha((root / "lock.json").read_bytes()),
        scope="raw_model_no_constraints_no_application_override",
    )
    if checkpoint:
        run.backend_id += "+" + arm
    save(directory / "run.json", run.model_dump())
    records, telemetry, checks = [], [], []
    with validation_mode(runtime.model):
        for index, incident in enumerate(incidents, 1):
            record, measurement = runtime.predict(incident.to_prompt_input(), run)
            records.append(record)
            telemetry.append(measurement)
            checks.append(assess(incident.to_prompt_input(), record))
            atomic_records(directory / "records.jsonl", records)
            save(directory / "telemetry.json", telemetry)
            save(directory / "application-checks.json", checks)
            save(
                root / "worker-progress.json",
                {"stage": split, "arm": arm, "completed": index, "total": 36},
            )
            print(f"{split} {arm}: {index}/36", flush=True)
            if measurement["inference_error"]:
                raise RuntimeError(measurement["inference_error"])
    metrics, review = evaluate_files(inputs, directory / "records.jsonl")
    save(directory / "metrics.json", metrics)
    summary = summarize(incidents, records)
    summary["baseline_only"] = summarize(
        [i for i in incidents if i.variant_tags == ["baseline"]],
        [r for i, r in zip(incidents, records, strict=True) if i.variant_tags == ["baseline"]],
    )
    save(directory / "summary.json", summary)
    (directory / "review-sample.jsonl").write_text("".join(json.dumps(r) + "\n" for r in review))
    return summary


def train(root, runtime):
    import torch

    incidents = read_incidents(root / "train.jsonl")
    examples = [encode(i, runtime.tokenizer) for i in incidents]
    approved = [json.loads(line) for line in (root / "train-tokens.jsonl").read_text().splitlines()]
    if examples != approved or len(examples) != 50:
        raise ValueError("Train tokens/targets differ from the approved preparation")
    runtime.model = add_adapter(runtime.model, runtime.config.revision)
    params = adapter_parameters(runtime.model)
    initial = {n: p.detach().cpu().clone() for n, p in params}
    optimizer = make_optimizer(runtime.model)
    state = {
        "status": "training",
        "optimizer_steps": 0,
        "microbatches": [],
        "steps": [],
        "trainable_parameters": sum(p.numel() for _, p in params),
    }
    checkpoints = []
    for epoch in (1, 2, 3):
        verify_prepared(root)
        groups = epoch_groups(examples, epoch)
        if [len(g) for g in groups] != [4] * 12 + [2]:
            raise ValueError("Unexpected accumulation schedule")
        state.update(epoch=epoch, epoch_order=[e["incident_id"] for g in groups for e in g])
        for group in groups:
            started = perf_counter()
            step = state["optimizer_steps"] + 1
            torch.cuda.reset_peak_memory_stats()

            def on_loss(identifier, loss, epoch=epoch, step=step):
                state["microbatches"].append(
                    {"epoch": epoch, "step": step, "incident_id": identifier, "loss": loss}
                )
                save(root / "train-progress.json", state)

            result = train_group(runtime.model, optimizer, group, "cuda", on_loss)
            torch.cuda.synchronize()
            result.update(
                epoch=epoch,
                step=step,
                group_size=len(group),
                elapsed_seconds=perf_counter() - started,
                gpu_peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                gpu_peak_reserved_bytes=torch.cuda.max_memory_reserved(),
            )
            state["steps"].append(result)
            state["optimizer_steps"] = step
            save(root / "train-progress.json", state)
            print(f"epoch {epoch}: optimizer step {step}/39", flush=True)
        optimizer.zero_grad(set_to_none=True)
        checkpoint = {
            "epoch": epoch,
            "optimizer_steps": epoch * 13,
            "execution_lock_sha256": sha((root / "lock.json").read_bytes()),
            "training_tokens_sha256": sha((root / "train-tokens.jsonl").read_bytes()),
            "dataset_manifest_sha256": DATA_PIN,
            "base_revision": runtime.config.revision,
        }
        pin = save_checkpoint(runtime.model, root / "checkpoints" / f"epoch-{epoch}", checkpoint)
        checkpoint["inventory_sha256"] = pin
        checkpoints.append(checkpoint)
        save(root / "checkpoints.json", checkpoints)
        verify_checkpoint(root, checkpoint)
        predict(runtime, root, "validation", f"epoch-{epoch}", checkpoint)
    if state["optimizer_steps"] != 39 or len(state["microbatches"]) != 150:
        raise ValueError("Training denominator changed")
    state["adapter_delta_squared"] = sum(
        (p.detach().cpu() - initial[n]).square().sum().item() for n, p in params
    )
    if state["adapter_delta_squared"] <= 0:
        raise ValueError("Adapter weights did not change")
    state["status"] = "complete"
    save(root / "train-progress.json", state)


def confirmed_checkpoint(root):
    lock = json.loads((root / "confirmation-lock.json").read_bytes())
    if lock["selection_sha256"] != sha((root / "selection.json").read_bytes()) or (
        lock["test_sha256"] != sha((root / "test.jsonl").read_bytes())
        or lock["lock_sha256"] != sha((root / "lock.json").read_bytes())
    ):
        raise ValueError("Post-selection test lock changed")
    selection = json.loads((root / "selection.json").read_bytes())
    if (
        lock["checkpoint"] != selection["checkpoint"]
        or lock["tensor_sha256"] != selection["tensor_sha256"]
    ):
        raise ValueError("Selected checkpoint identity changed")
    checkpoint = lock["checkpoint"]
    path = verify_checkpoint(root, checkpoint)
    inventory(path, checkpoint["inventory_sha256"])
    if sha((path / "adapter_model.safetensors").read_bytes()) != lock["tensor_sha256"]:
        raise ValueError("Selected adapter tensor changed")
    return path, checkpoint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument(
        "--stage",
        choices=("train-validation", "base-validation", "old-validation", "test"),
        required=True,
    )
    parser.add_argument("--arm", choices=("base", "old-lora", "new-lora"))
    args = parser.parse_args()
    if args.stage != "test" and args.arm is not None:
        parser.error("Only test confirmation accepts --arm")
    root = args.root.resolve()
    project = verify_prepared(root)  # All source/data checks precede CUDA/model loading.
    if Path(__file__).resolve() != project / "src/logmind/abstention_worker.py":
        raise ValueError("Worker was imported from a different checkout")
    claim = root / f"{args.stage}-{args.arm or 'worker'}.started"
    with claim.open("x"):
        pass
    if args.stage == "test":
        if args.arm is None:
            raise ValueError("Test confirmation requires an explicit arm")
        selected_path, checkpoint = confirmed_checkpoint(root)
    import torch

    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise ValueError("V2 execution requires BF16 CUDA")
    free, total = torch.cuda.mem_get_info()
    save(
        root / f"{args.stage}-{args.arm or 'worker'}-gpu.json",
        {"initial_free_bytes": free, "total_bytes": total, "name": torch.cuda.get_device_name()},
    )
    config = read_config(root / "model-config.json")
    save(root / "worker-progress.json", {"stage": args.stage, "phase": "loading", "arm": args.arm})
    started = perf_counter()
    if args.stage == "old-validation" or args.stage == "test" and args.arm == "old-lora":
        from logmind.web.adapter import load

        runtime, old_metadata = load(config, project)
        checkpoint = old_metadata
    else:
        runtime = LocalModel(config)
        if args.stage == "test" and args.arm == "new-lora":
            import torch
            from peft import PeftModel

            runtime.model = PeftModel.from_pretrained(
                runtime.model,
                selected_path,
                is_trainable=False,
                local_files_only=True,
                autocast_adapter_dtype=True,
            ).eval()
            adapters = [p for n, p in runtime.model.named_parameters() if "lora_" in n]
            if not adapters or any(p.dtype != torch.float32 for p in adapters):
                raise ValueError("Adapter inference must retain FP32 precision")
            runtime.model.requires_grad_(False)
    save(
        root / f"{args.stage}-{args.arm or 'worker'}-environment.json",
        {**runtime.environment, "model_load_seconds": perf_counter() - started},
    )
    if args.stage == "train-validation":
        train(root, runtime)
    elif args.stage == "base-validation":
        predict(runtime, root, "validation", "base")
    elif args.stage == "old-validation":
        predict(runtime, root, "validation", "old-lora", checkpoint)
    else:
        predict(runtime, root, "test", args.arm, checkpoint if args.arm != "base" else None)


if __name__ == "__main__":
    main()
