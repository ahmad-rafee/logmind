"""Optional CUDA training worker; dispatched only after CPU execution-lock verification."""

import json
import resource
import subprocess
from time import perf_counter

from logmind.jsonl import read_incidents, write_jsonl
from logmind.local_model import LocalModel, MemoryMonitor, read_config
from logmind.model_pipeline import model_run_manifest
from logmind.phase1 import save, sha
from logmind.pipeline import evaluate_files
from logmind.training_plan import SETTINGS
from logmind.training_runner import PLAN_PIN, verify_checkpoint, verify_prepared
from logmind.training_runtime import (
    adapter_parameters,
    add_adapter,
    epoch_groups,
    make_optimizer,
    save_checkpoint,
    train_group,
    validation_mode,
)
from logmind.training_targets import encode_train


def atomic_records(path, records):
    temporary = path.with_suffix(".jsonl.tmp")
    write_jsonl(temporary, records)
    temporary.replace(path)


def validation(runtime, output, arm, checkpoint=None):
    directory = output / "validation" / arm
    directory.mkdir(parents=True, exist_ok=False)
    checksum = sha((output / "validation.jsonl").read_bytes())
    run = model_run_manifest(runtime.config, runtime, checksum, "validation")
    run = run.model_copy(
        update={
            "run_id": f"phase2-{arm}-{run.run_id}",
            "environment": {
                **run.environment,
                "arm": arm,
                "execution_lock_sha256": sha((output / "execution-lock.json").read_bytes()),
                "checkpoint": checkpoint,
                "training_optimizer_retained": arm != "base",
            },
        }
    )
    save(directory / "run.json", run.model_dump())
    rows, telemetry = [], []
    with validation_mode(runtime.model):
        warmup = read_incidents(output / "warmup.jsonl")[0]
        warm_run = run.model_copy(
            update={
                "run_id": f"discarded-warmup-{run.run_id}",
                "dataset_sha256": sha((output / "warmup.jsonl").read_bytes()),
                "environment": {
                    **run.environment,
                    "split": "train",
                    "scope": "discarded_train_warmup",
                },
            }
        )
        record, measurement = runtime.predict(warmup.to_prompt_input(), warm_run)
        save(
            directory / "discarded-train-warmup.json",
            {
                "record": record.model_dump(),
                "measurement": measurement,
            },
        )
        for index, incident in enumerate(read_incidents(output / "validation.jsonl"), 1):
            if incident.split != "validation":
                raise ValueError("Validation worker cannot predict another split")
            record, measurement = runtime.predict(incident.to_prompt_input(), run)
            rows.append(record)
            telemetry.append(measurement)
            atomic_records(directory / "records.jsonl", rows)
            save(directory / "telemetry.json", telemetry)
            save(directory / "progress.json", {"predictions": index, "expected": 50})
            print(f"{arm}: validation {index}/50", flush=True)
    metrics, review = evaluate_files(output / "validation.jsonl", directory / "records.jsonl")
    metrics["inference_errors"] = sum(t["inference_error"] is not None for t in telemetry)
    save(directory / "metrics.json", metrics)
    (directory / "review-sample.jsonl").write_text("".join(json.dumps(r) + "\n" for r in review))
    return metrics


def execute(project, output, plan, mode):
    state = {
        "status": "preparing",
        "mode": mode,
        "optimizer_steps": 0,
        "microbatches": [],
        "steps": [],
    }
    state_path = output / f"{mode}-progress.json"
    save(state_path, state)
    try:
        import torch

        if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
            raise ValueError("Training execution requires BF16-capable CUDA")
        config = read_config(project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json")
        free, total = torch.cuda.mem_get_info()
        hardware = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv"],
            check=True,
            capture_output=True,
            text=True,
            timeout=15,
        ).stdout
        torch.cuda.reset_peak_memory_stats()
        load_start = perf_counter()
        runtime = LocalModel(config)  # Fresh, pinned base; no pilot weights or resume.
        torch.cuda.synchronize()
        save(
            output / f"{mode}-environment.json",
            {
                **runtime.environment,
                "initial_cuda_free_bytes": free,
                "cuda_total_bytes": total,
                "nvidia_smi": hardware,
                "model_load_seconds": perf_counter() - load_start,
                "load_peak_allocated_bytes": torch.cuda.max_memory_allocated(),
                "load_peak_reserved_bytes": torch.cuda.max_memory_reserved(),
            },
        )
        if mode == "base-validation":
            validation(runtime, output, "base")
            state["status"] = "complete"
            return
        if mode != "train-validation":
            raise ValueError("Training worker has no test-inference mode")
        train = read_incidents(output / "train.jsonl")
        # Recreate every answer and exact token ID from the approved source before
        # constructing adapters or allowing the first gradient computation.
        examples = [encode_train(i, runtime.tokenizer) for i in train]
        approved = [
            json.loads(line) for line in (output / "targets.jsonl").read_text().splitlines()
        ]
        for current, archived in zip(examples, approved, strict=True):
            if any(archived.get(k) != v for k, v in current.items()):
                raise ValueError("Regenerated train target/token IDs differ from approved audit")
        if len(examples) != 50:
            raise ValueError("Training must retain exactly 50 examples")
        runtime.model = add_adapter(runtime.model, config.revision)
        params = adapter_parameters(runtime.model)
        initial = {name: p.detach().cpu().clone() for name, p in params}
        optimizer = make_optimizer(runtime.model)
        state.update(
            status="running",
            trainable_parameters=sum(p.numel() for _, p in params),
            trainable_names=[n for n, _ in params],
            setup_peak_allocated_bytes=torch.cuda.max_memory_allocated(),
            setup_peak_reserved_bytes=torch.cuda.max_memory_reserved(),
        )
        checkpoints = []
        for epoch in range(1, 4):
            verify_prepared(output)
            groups = epoch_groups(examples, epoch)
            if len(groups) != 13 or [len(g) for g in groups] != [4] * 12 + [2]:
                raise ValueError("Epoch accumulation schedule differs from scientific plan")
            state.update(epoch=epoch, epoch_order=[e["incident_id"] for g in groups for e in g])
            for group in groups:
                step = state["optimizer_steps"] + 1
                state["current_step"] = step
                save(state_path, state)
                torch.cuda.synchronize()
                torch.cuda.reset_peak_memory_stats()
                start = perf_counter()

                def on_loss(incident_id, loss, epoch=epoch, step=step):
                    state["microbatches"].append(
                        {"epoch": epoch, "step": step, "incident_id": incident_id, "loss": loss}
                    )
                    save(state_path, state)  # Preserve even a failed partial group.

                with MemoryMonitor() as monitor:
                    result = train_group(runtime.model, optimizer, group, "cuda", on_loss)
                    torch.cuda.synchronize()
                result.update(
                    epoch=epoch,
                    optimizer_step=step,
                    group_size=len(group),
                    incident_ids=[e["incident_id"] for e in group],
                    elapsed_seconds=perf_counter() - start,
                    gpu_peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                    gpu_peak_reserved_bytes=torch.cuda.max_memory_reserved(),
                    peak_rss_bytes=monitor.peak,
                )
                state["steps"].append(result)
                state["optimizer_steps"] = step
                save(state_path, state)
                print(f"epoch {epoch}/3 optimizer step {step}/39", flush=True)
            optimizer.zero_grad(set_to_none=True)
            metadata = {
                "epoch": epoch,
                "optimizer_steps": state["optimizer_steps"],
                "scientific_plan_sha256": PLAN_PIN,
                "execution_lock_sha256": sha((output / "execution-lock.json").read_bytes()),
                "base_revision": config.revision,
                "settings": SETTINGS,
                "train_sha256": plan["split_sha256"]["train"],
                "targets_sha256": sha((output / "targets.jsonl").read_bytes()),
            }
            pin = save_checkpoint(
                runtime.model, output / "checkpoints" / f"epoch-{epoch}", metadata
            )
            checkpoint = {"epoch": epoch, "inventory_sha256": pin}
            checkpoints.append(checkpoint)
            save(output / "checkpoints.json", checkpoints)
            verify_checkpoint(output, checkpoint)
            validation(runtime, output, f"epoch-{epoch}", checkpoint)
            if not runtime.model.training:
                raise ValueError("Validation did not restore training mode")
        delta = sum((p.detach().cpu() - initial[name]).square().sum().item() for name, p in params)
        if (
            not 0 < delta < float("inf")
            or state["optimizer_steps"] != 39
            or len(state["microbatches"]) != 150
        ):
            raise ValueError("Training updates or complete-run counts failed")
        state.update(status="complete", adapter_update_squared_l2=delta)
    except Exception as exc:
        state.update(
            status="failed", error_type=type(exc).__name__, error=str(exc), resume_supported=False
        )
        if "torch" in locals() and torch.cuda.is_initialized():
            state.update(
                failure_peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                failure_peak_reserved_bytes=torch.cuda.max_memory_reserved(),
            )
        raise
    finally:
        state["process_lifetime_peak_rss_bytes"] = (
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
        )
        save(state_path, state)
