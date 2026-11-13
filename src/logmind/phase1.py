"""Development-only paired prompt comparison; Phase 0 source and test artifacts stay fixed."""

import hashlib
import json
import statistics
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from logmind import local_model, phase1_runtime, prompts
from logmind.benchmark import percentile
from logmind.context_selection import SelectorConfig, select_context
from logmind.freezing import verify_frozen
from logmind.jsonl import read_incidents, write_jsonl
from logmind.local_model import read_config
from logmind.model_pipeline import model_run_manifest
from logmind.phase1_prompts import (
    CONTEXT_V2_VARIANTS,
    CONTEXT_VARIANTS,
    VARIANTS,
    experiment_messages,
    presentation_input,
    restore_input,
    selector_config,
)
from logmind.pipeline import evaluate_files


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def save(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


def settings(path):
    expected = {
        "experiment_id": "phase1-format-v1",
        "variants": list(VARIANTS),
        "dataset_manifest_sha256": (
            "c60c7ebcdbcee390c571627dc1e2b444eb380e6197f64304eb42bc3d17b04d87"
        ),
        "model_config_sha256": "63f3140f1dfdff742c21abd2baa2b304d3dc9259140953372284a9c63dd50040",
        "order": "alternate_per_incident",
        "warmup": "one_longest_train_input_per_variant",
        "selection_metric": "full_denominator_validation_accuracy",
        "repair": False,
        "context_selection": False,
    }
    supplied = json.loads(path.read_bytes())
    if supplied.get("experiment_id") == "phase1-context-v1":
        expected.update(
            experiment_id="phase1-context-v1",
            variants=list(CONTEXT_VARIANTS),
            order="rotate_per_incident",
            context_selection=SelectorConfig().model_dump(),
        )
    elif supplied.get("experiment_id") == "phase1-context-v2":
        expected.update(
            experiment_id="phase1-context-v2",
            variants=list(CONTEXT_V2_VARIANTS),
            order="rotate_per_incident",
            context_selection=SelectorConfig(version="context-v2").model_dump(),
        )
    if supplied != expected:
        raise ValueError(
            "Unknown experiment settings; create/version a separate experiment explicitly"
        )
    return supplied


def audit_input(incident, variant):
    visible = incident.to_prompt_input()
    chat = experiment_messages(visible, variant)
    restored = restore_input(chat, variant)
    original = {item.id: item.model_dump() for item in visible.observations}
    selected, _ = presentation_input(visible, variant)
    expected = {item.id: item.model_dump() for item in selected.observations}
    actual = {item.id: item.model_dump() for item in restored.observations}
    if visible.incident_id != restored.incident_id or expected != actual:
        raise ValueError("Presentation changed or removed observations")
    return {
        "incident_id": incident.id,
        "observations": len(original),
        "retained_observations": len(actual),
        "gold_evidence": len(incident.evidence),
        "retained_gold_excerpts": sum(
            evidence.observation_id in actual
            and evidence.excerpt in actual[evidence.observation_id]["text"]
            for evidence in incident.evidence
        ),
        "user_utf8_bytes": len(chat[1]["content"].encode()),
        "messages_sha256": sha(json.dumps(chat, ensure_ascii=False).encode()),
    }


def prepare(dataset, output, experiment, model_config, split="validation", smoke=False):
    if split not in {"train", "validation"}:
        raise ValueError("Phase 1 development accepts train/validation only; no test inference")
    if smoke and split != "train":
        raise ValueError("Smoke sampling is train-only; validation comparisons use the full split")
    if output.exists():
        raise ValueError("Choose a new experiment output directory")
    if output.resolve().is_relative_to(dataset.resolve()) or output.resolve().is_relative_to(
        experiment.resolve().parent.parent / "reports"
    ):
        raise ValueError("Experiment output cannot be inside frozen data or published reports")
    config = settings(experiment)
    if sha(model_config.read_bytes()) != config["model_config_sha256"]:
        raise ValueError("Model config differs from the fixed Phase 0 comparison runtime")
    verify_frozen(dataset, config["dataset_manifest_sha256"])
    incidents = read_incidents(dataset / f"{split}.jsonl")
    if smoke:
        incidents = [
            min(
                (item for item in incidents if item.category == category),
                key=lambda item: sha(f"42:{item.id}".encode()),
            )
            for category in sorted({item.category for item in incidents})
        ]
    audit = {
        variant: [audit_input(incident, variant) for incident in incidents]
        for variant in config["variants"]
    }
    output.mkdir(parents=True)
    if smoke:
        write_jsonl(output / "inputs.jsonl", incidents)
    else:
        (output / "inputs.jsonl").write_bytes((dataset / f"{split}.jsonl").read_bytes())
    (output / "model-config.json").write_bytes(model_config.read_bytes())
    (output / "experiment.json").write_bytes(experiment.read_bytes())
    source_hashes = {}
    source_dir = output / "source"
    source_dir.mkdir()
    for name in (
        "phase1.py",
        "phase1_prompts.py",
        "phase1_runtime.py",
        "phase1_tokens.py",
        "context_selection.py",
        "prompts.py",
        "local_model.py",
        "model_pipeline.py",
        "evaluation.py",
        "rules.py",
        "schemas.py",
        "pipeline.py",
        "jsonl.py",
        "benchmark.py",
    ):
        content = Path(__file__).with_name(name).read_bytes()
        (source_dir / name).write_bytes(content)
        source_hashes[name] = sha(content)
    plan = {
        **config,
        "status": "prepared_before_inference",
        "created_at": datetime.now(UTC).isoformat(),
        "split": split,
        "scope": "train-smoke" if smoke else f"full-{split}",
        "n": len(incidents),
        "scenarios": len({item.scenario_id for item in incidents}),
        "inputs_sha256": sha((output / "inputs.jsonl").read_bytes()),
        "split_sha256": sha((dataset / f"{split}.jsonl").read_bytes()),
        "source_sha256": source_hashes,
        "experiment_sha256": sha(experiment.read_bytes()),
        "system_prompt_sha256": sha(prompts.SYSTEM_PROMPT.encode()),
        "audit": audit,
        "reviewed_hallucination_rate": None,
        "policy": (
            "Whole-observation selection only when configured; no text truncation, response "
            "repair, or test selection. "
            "Gold is used for offline audit/evaluation only. One paired warm pass is not a "
            "repeated cold/warm benchmark."
        ),
    }
    save(output / "plan.json", plan)
    for variant in config["variants"]:
        path = output / variant
        path.mkdir()
        visible_incidents = [evaluation_incident(item, variant) for item in incidents]
        if variant.startswith("selected-"):
            write_jsonl(path / "inputs.jsonl", visible_incidents)
        else:
            (path / "inputs.jsonl").write_bytes((output / "inputs.jsonl").read_bytes())
        if variant.startswith("selected-"):
            write_jsonl(
                path / "selection.jsonl",
                [
                    select_context(item.to_prompt_input(), selector_config(variant))
                    for item in incidents
                ],
            )
        (path / "messages.jsonl").write_text(
            "".join(
                json.dumps(
                    {
                        "incident_id": item.id,
                        "messages": experiment_messages(item.to_prompt_input(), variant),
                    },
                    ensure_ascii=False,
                )
                + "\n"
                for item in incidents
            )
        )
    return plan, incidents


def evaluation_incident(incident, variant):
    """Retain original gold category; restrict reference/review context to visible facts.

    Original complete gold evidence remains in the root input for retention audits.
    The per-arm evaluator input cannot contain gold excerpts from dropped observations.
    """
    visible, _ = presentation_input(incident.to_prompt_input(), variant)
    identifiers = {item.id for item in visible.observations}
    return incident.model_copy(
        update={
            "observations": visible.observations,
            "evidence": [item for item in incident.evidence if item.observation_id in identifiers],
        }
    )


def run_experiment(
    dataset, output, experiment, model_config, split="validation", smoke=False, model_factory=None
):
    plan, incidents = prepare(dataset, output, experiment, model_config, split, smoke)
    try:
        return run_prepared(dataset, output, plan, incidents, model_factory)
    except (Exception, KeyboardInterrupt) as error:
        progress = (
            json.loads((output / "progress.json").read_text())
            if (output / "progress.json").exists()
            else {}
        )
        progress.update(
            status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
            error=str(error),
        )
        save(output / "progress.json", progress)
        raise


def run_prepared(dataset, output, plan, incidents, model_factory):
    split = plan["split"]
    variants = tuple(plan["variants"])
    save(output / "progress.json", {"status": "loading", "completed_predictions": 0})
    config = read_config(output / "model-config.json")
    start = perf_counter()
    model = (model_factory or phase1_runtime.PresentationModel)(config)
    load_seconds = perf_counter() - start
    train = read_incidents(dataset / "train.jsonl")
    warmup = max(train, key=lambda item: len(json.dumps(item.to_prompt_input().model_dump())))
    write_jsonl(output / "warmup-input.jsonl", [warmup])
    manifests, records, telemetry = {}, {}, {}
    identifier = uuid4().hex
    for variant in variants:
        arm_checksum = sha((output / variant / "inputs.jsonl").read_bytes())
        manifest = model_run_manifest(config, model, arm_checksum, split)
        manifest.run_id = f"phase1-{identifier}-{variant}"
        manifest.prompt_version = variant
        manifest.decoding_settings["prompt_version"] = variant
        manifest.environment.update(
            experiment_id=plan["experiment_id"],
            presentation=variant,
            presentation_source_sha256=plan["source_sha256"]["phase1_prompts.py"],
            adapter_source_sha256=plan["source_sha256"]["phase1_runtime.py"],
            runner_source_sha256=plan["source_sha256"]["phase1.py"],
            base_inference_source_sha256=sha(Path(local_model.__file__).read_bytes()),
            context_selector_source_sha256=plan["source_sha256"]["context_selection.py"],
        )
        manifests[variant] = manifest
        records[variant], telemetry[variant] = [], []
        save(output / variant / "run.json", manifest.model_dump())
        warmup_run = manifest.model_copy(deep=True)
        warmup_run.run_id += "-discarded-warmup"
        warmup_path = output / variant / "warmup-input.jsonl"
        if variant.startswith("selected-"):
            write_jsonl(warmup_path, [evaluation_incident(warmup, variant)])
        else:
            warmup_path.write_bytes((output / "warmup-input.jsonl").read_bytes())
        warmup_run.dataset_sha256 = sha(warmup_path.read_bytes())
        warmup_run.environment.update(split="train", scope="discarded-warmup")
        record, measurement = model.predict(warmup.to_prompt_input(), warmup_run, variant)
        save(
            output / variant / "discarded-warmup.json",
            {"record": record.model_dump(), "measurement": measurement},
        )
        if measurement.get("inference_error"):
            raise ValueError("Warmup inference failed; no measured comparison was started")
    progress = {
        "status": "running",
        "completed_predictions": 0,
        "total_predictions": len(incidents) * len(variants),
    }
    save(output / "progress.json", progress)
    for index, incident in enumerate(incidents):
        if plan["order"] == "rotate_per_incident":
            offset = index % len(variants)
            order = variants[offset:] + variants[:offset]
        else:
            order = variants if index % 2 == 0 else tuple(reversed(variants))
        for variant in order:
            record, measurement = model.predict(
                incident.to_prompt_input(), manifests[variant], variant
            )
            records[variant].append(record)
            telemetry[variant].append(
                {**measurement, "pair_index": index, "order_in_pair": order.index(variant)}
            )
            path = output / variant
            temporary = path / "records.jsonl.tmp"
            write_jsonl(temporary, records[variant])
            temporary.replace(path / "records.jsonl")
            temporary = path / "telemetry.jsonl.tmp"
            temporary.write_text("".join(json.dumps(item) + "\n" for item in telemetry[variant]))
            temporary.replace(path / "telemetry.jsonl")
            progress.update(
                completed_predictions=progress["completed_predictions"] + 1,
                incident_id=incident.id,
                variant=variant,
            )
            save(output / "progress.json", progress)
            print(
                f"Phase 1 {progress['completed_predictions']}/{progress['total_predictions']}: "
                f"{variant}; {incident.id}; {measurement['input_tokens']} in / "
                f"{measurement['output_tokens']} out",
                flush=True,
            )
    comparison = {
        "status": "complete",
        "split": split,
        "scope": plan["scope"],
        "n_per_arm": len(incidents),
        "model_load_seconds": load_seconds,
        "discarded_warmup_incident_id": warmup.id,
        "variants": {},
        "decision": (
            "No final configuration selected; context comparison, factual review, "
            "and the final experiment lock remain pending."
        ),
        "latency_policy": (
            "One shared loaded model; one train warmup per arm; " + plan["order"] + ". "
            "Single-pass warm timings, not repeated benchmark results or Phase 0 cold comparisons."
        ),
    }
    for variant in variants:
        path = output / variant
        metrics, sample = evaluate_files(path / "inputs.jsonl", path / "records.jsonl")
        save(path / "metrics.json", metrics)
        (path / "review-sample.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in sample)
        )
        valid = [
            record.prediction
            for record in records[variant]
            if record.prediction is not None
            and not (record.parse_errors or record.schema_errors or record.reference_errors)
        ]
        write_jsonl(path / "predictions-valid-only.jsonl", valid)
        measurements = telemetry[variant]
        comparison["variants"][variant] = {
            "metrics": metrics,
            "input_tokens": {
                "min": min(row["input_tokens"] for row in measurements),
                "median": statistics.median(row["input_tokens"] for row in measurements),
                "max": max(row["input_tokens"] for row in measurements),
            },
            "warm_single_pass_seconds": {
                "median": statistics.median(row["elapsed_seconds"] for row in measurements),
                "p95": percentile([row["elapsed_seconds"] for row in measurements], 0.95),
            },
            "inference_errors": sum(row.get("inference_error") is not None for row in measurements),
            "retained_observations": sum(
                row["retained_observations"] for row in plan["audit"][variant]
            ),
            "retained_gold_excerpts": sum(
                row["retained_gold_excerpts"] for row in plan["audit"][variant]
            ),
        }
    save(output / "comparison.json", comparison)
    progress["status"] = "complete"
    save(output / "progress.json", progress)
    return comparison
