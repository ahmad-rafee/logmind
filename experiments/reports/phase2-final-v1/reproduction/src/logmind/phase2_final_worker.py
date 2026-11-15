"""Fresh final worker; cold timing begins before application/runtime imports."""

from time import perf_counter

PROCESS_START = perf_counter()


def load_model(config, root, arm):
    import torch
    from peft import PeftModel

    from logmind.local_model import LocalModel

    runtime = LocalModel(config)
    if arm == "lora-v1":
        runtime.model = PeftModel.from_pretrained(
            runtime.model,
            root / "adapter",
            is_trainable=False,
            local_files_only=True,
            autocast_adapter_dtype=True,
        ).eval()
        adapters = [(n, p) for n, p in runtime.model.named_parameters() if "lora_" in n]
        if not adapters or any(p.dtype != torch.float32 for _, p in adapters):
            raise ValueError("Final adapters must retain FP32 precision")
    runtime.model.eval()
    runtime.model.requires_grad_(False)
    return runtime


def main():
    import argparse
    from pathlib import Path

    from logmind.jsonl import read_incidents
    from logmind.local_model import read_config
    from logmind.model_pipeline import model_run_manifest
    from logmind.phase1 import save, sha
    from logmind.phase2_final import ARMS, verify_prepared
    from logmind.training_worker import atomic_records

    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--mode", choices=["confirmation", "cold", "warm"], required=True)
    parser.add_argument("--arm", choices=ARMS, required=True)
    parser.add_argument("--incident-id")
    parser.add_argument("--repetition", type=int, default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root, project = args.root, Path(__file__).resolve().parents[2]
    lock = verify_prepared(project, root)  # Before any optional model construction.
    stage = "confirmation" if args.mode == "confirmation" else "benchmark"
    inputs_path = root / stage / "inputs.jsonl"
    inputs = read_incidents(inputs_path)
    if args.mode == "cold":
        if (
            not args.output
            or args.output.exists()
            or args.incident_id not in lock["benchmark_ids"]
            or args.repetition not in (1, 2, 3)
        ):
            raise ValueError("Cold mode requires a fixed case/repetition and new output")
        inputs = [next(i for i in inputs if i.id == args.incident_id)]
        claim = args.output.with_suffix(".started")
    else:
        claim = root / stage / args.arm / f"{args.mode}.started"
    with claim.open("x"):
        pass
    runtime = load_model(read_config(root / "model-config.json"), root, args.arm)
    run = model_run_manifest(runtime.config, runtime, sha(inputs_path.read_bytes()), "test")
    run.run_id = (
        f"phase2-final-{args.mode}-{args.arm}-{sha((root / 'lock.json').read_bytes())[:12]}"
    )
    run.environment.update(
        arm=args.arm,
        scope=args.mode,
        final_lock_sha256=sha((root / "lock.json").read_bytes()),
        adapter_inventory_sha256=lock["selected_checkpoint"]["inventory_sha256"]
        if args.arm == "lora-v1"
        else None,
        runtime_versions=lock["runtime_versions"],
        prior_test_visibility=lock["prior_test_visibility"],
    )
    directory = root / stage / args.arm
    if args.mode != "cold":
        warmup = read_incidents(root / "warmup.jsonl")[0]
        warm_run = run.model_copy(deep=True)
        warm_run.run_id += "-discarded-train-warmup"
        warm_run.dataset_sha256 = sha((root / "warmup.jsonl").read_bytes())
        warm_run.environment.update(scope="discarded-train-warmup", split="train")
        record, measurement = runtime.predict(warmup.to_prompt_input(), warm_run)
        save(
            directory / "discarded-warmup.json",
            {"record": record.model_dump(), "measurement": measurement},
        )
        if measurement["inference_error"]:
            raise RuntimeError("Discarded warmup failed")
    results = []
    for rep in range(1, 4) if args.mode == "warm" else [args.repetition]:
        for incident in inputs:
            record, measurement = runtime.predict(
                incident.to_prompt_input(), run, reset_peak_memory=args.mode != "cold"
            )
            if args.mode == "cold":
                measurement["prediction_elapsed_seconds"] = measurement["elapsed_seconds"]
                measurement["elapsed_seconds"] = perf_counter() - PROCESS_START
                measurement["peak_rss_bytes"] = measurement["process_lifetime_peak_rss_bytes"]
                measurement["generated_tokens_per_second"] = (
                    measurement["output_tokens"] / measurement["elapsed_seconds"]
                )
            results.append(
                {"record": record.model_dump(), "measurement": measurement, "repetition": rep}
            )
            destination = args.output if args.mode == "cold" else directory / "results.json"
            save(destination, {"arm": args.arm, "mode": args.mode, "results": results})
            if args.mode != "cold":
                atomic_records(
                    directory / "records.jsonl",
                    [record.model_validate(r["record"]) for r in results],
                )
                save(
                    root / "progress.json",
                    {
                        "status": "running",
                        "stage": args.mode,
                        "arm": args.arm,
                        "completed": len(results),
                        "total": 50 if args.mode == "confirmation" else 24,
                    },
                )
            print(f"Final {args.mode}: {args.arm} {len(results)}; {incident.id}", flush=True)


if __name__ == "__main__":
    main()
