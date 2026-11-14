"""Fresh-process final worker; timer starts before application/runtime imports."""

from time import perf_counter

PROCESS_START = perf_counter()


def main():
    import argparse
    import json
    from pathlib import Path

    from logmind.jsonl import read_incidents, write_jsonl
    from logmind.local_model import read_config
    from logmind.model_pipeline import model_run_manifest
    from logmind.phase1 import evaluation_incident, save, sha
    from logmind.phase1_final import ARMS, verify_lock
    from logmind.phase1_runtime import PresentationModel

    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--mode", choices=["confirmation", "cold", "warm"], required=True)
    parser.add_argument("--arm", choices=ARMS)
    parser.add_argument("--incident-id")
    parser.add_argument("--repetition", type=int, default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = args.root
    project = Path(__file__).resolve().parents[2]
    lock = verify_lock(project, root / "lock.json")
    stage = "confirmation" if args.mode == "confirmation" else "benchmark"
    inputs = read_incidents(root / stage / "inputs.jsonl")
    original = read_incidents(project / "data/frozen/v1/test.jsonl")
    by_id = {item.id: item for item in original}
    expected_ids = (
        [item.id for item in original]
        if stage == "confirmation"
        else lock["benchmark_incident_ids"]
    )
    if [item.model_dump() for item in inputs] != [by_id[key].model_dump() for key in expected_ids]:
        raise ValueError("Original worker inputs differ from the locked release")
    train = read_incidents(project / "data/frozen/v1/train.jsonl")
    expected_warmup = max(
        train, key=lambda item: len(json.dumps(item.to_prompt_input().model_dump()))
    )
    if read_incidents(root / "warmup-input.jsonl") != [expected_warmup]:
        raise ValueError("Train warmup differs from the fixed policy")
    config = read_config(root / "model-config.json")
    if sha((root / "model-config.json").read_bytes()) != lock["model_config_sha256"]:
        raise ValueError("Copied model configuration changed")
    for arm in ARMS:
        expected = [evaluation_incident(i, arm).model_dump() for i in inputs]
        if [
            i.model_dump() for i in read_incidents(root / stage / arm / "inputs.jsonl")
        ] != expected:
            raise ValueError("Actual arm context differs from source policy")
    model = PresentationModel(config)

    def manifest(arm):
        run = model_run_manifest(
            config,
            model,
            sha((root / stage / arm / "inputs.jsonl").read_bytes()),
            "test-confirmation" if args.mode == "confirmation" else "test-benchmark",
        )
        run.run_id = f"phase1-final-{args.mode}-{arm}-{sha((root / 'lock.json').read_bytes())[:12]}"
        run.prompt_version = arm
        run.decoding_settings["prompt_version"] = arm
        run.environment.update(
            final_lock_sha256=sha((root / "lock.json").read_bytes()),
            scope=args.mode,
            context_selector_source_sha256=lock["source_sha256"]["context_selection.py"],
            prior_test_visibility=lock["prior_test_visibility"],
        )
        return run

    runs = {arm: manifest(arm) for arm in ARMS}
    if args.mode == "cold":
        if not args.arm or not args.output or not args.incident_id or args.output.exists():
            raise ValueError("Cold mode requires one arm/case and a new output")
        incident = next(i for i in inputs if i.id == args.incident_id)
        record, measurement = model.predict(
            incident.to_prompt_input(), runs[args.arm], args.arm, reset_peak_memory=False
        )
        measurement["prediction_elapsed_seconds"] = measurement["elapsed_seconds"]
        measurement["elapsed_seconds"] = perf_counter() - PROCESS_START
        measurement["peak_rss_bytes"] = measurement["process_lifetime_peak_rss_bytes"]
        measurement["generated_tokens_per_second"] = (
            measurement["output_tokens"] / measurement["elapsed_seconds"]
        )
        save(
            args.output,
            {
                "arm": args.arm,
                "mode": "cold",
                "results": [
                    {
                        "record": record.model_dump(),
                        "measurement": measurement,
                        "repetition": args.repetition,
                    }
                ],
            },
        )
        return

    results = {arm: [] for arm in ARMS}
    warmup = read_incidents(root / "warmup-input.jsonl")[0]
    for arm in ARMS:
        path = root / stage / arm
        warmup_path = path / "discarded-warmup-input.jsonl"
        write_jsonl(warmup_path, [evaluation_incident(warmup, arm)])
        warmup_run = runs[arm].model_copy(deep=True)
        warmup_run.run_id += "-discarded-train-warmup"
        warmup_run.dataset_sha256 = sha(warmup_path.read_bytes())
        warmup_run.environment.update(scope="discarded-train-warmup", split="train")
        record, measurement = model.predict(warmup.to_prompt_input(), warmup_run, arm)
        save(
            path / "discarded-warmup.json",
            {"record": record.model_dump(), "measurement": measurement},
        )
        if measurement["inference_error"]:
            raise RuntimeError("Warmup inference failed")
    repetitions = 1 if args.mode == "confirmation" else 3
    completed = 0
    total = len(inputs) * 2 * repetitions
    for repetition in range(1, repetitions + 1):
        for index, incident in enumerate(inputs):
            order = ARMS if (index + repetition) % 2 else tuple(reversed(ARMS))
            for arm in order:
                record, measurement = model.predict(incident.to_prompt_input(), runs[arm], arm)
                results[arm].append(
                    {
                        "record": record.model_dump(),
                        "measurement": measurement,
                        "repetition": repetition,
                        "incident_index": index,
                        "order_in_pair": order.index(arm),
                    }
                )
                path = root / stage / arm
                save(path / "results.json", {"mode": args.mode, "results": results[arm]})
                write_jsonl(
                    path / "records.jsonl",
                    [record.model_validate(item["record"]) for item in results[arm]],
                )
                temporary = path / "telemetry.jsonl.tmp"
                temporary.write_text(
                    "".join(
                        json.dumps(
                            {
                                **item["measurement"],
                                "repetition": item["repetition"],
                                "order_in_pair": item["order_in_pair"],
                            }
                        )
                        + "\n"
                        for item in results[arm]
                    )
                )
                temporary.replace(path / "telemetry.jsonl")
                completed += 1
                save(
                    root / "progress.json",
                    {
                        "status": "running",
                        "stage": args.mode,
                        "completed": completed,
                        "total": total,
                    },
                )
                print(f"Final {args.mode} {completed}/{total}: {arm}; {incident.id}", flush=True)


if __name__ == "__main__":
    main()
