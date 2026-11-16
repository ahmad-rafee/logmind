"""One cancellable inference process. It reads only strict, evidence-only inputs."""

import hashlib
import json
import platform
import sys
import traceback
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from logmind import __version__, rules
from logmind.evaluation import parse_response
from logmind.jsonl import read_jsonl, write_jsonl
from logmind.schemas import PromptInput, RunManifest
from logmind.web.evidence_check import VERSION as EVIDENCE_CHECK_VERSION
from logmind.web.evidence_check import assess
from logmind.web.jobs import atomic_json, read_object


def run(directory: Path) -> None:
    job = read_object(directory / "job.json")
    progress = {"phase": "loading", "completed": 0, "error": None, "model_load_seconds": None}
    atomic_json(directory / "progress.json", progress)
    inputs = list(read_jsonl(directory / "inputs.jsonl", PromptInput))
    checksum = hashlib.sha256((directory / "inputs.jsonl").read_bytes()).hexdigest()
    sources = directory / "source"
    sources.mkdir()
    hashes = {}
    for name in (
        "rules.py",
        "evaluation.py",
        "schemas.py",
        "prompts.py",
        "local_model.py",
        "model_pipeline.py",
    ):
        content = (Path(rules.__file__).parent / name).read_bytes()
        (sources / name).write_bytes(content)
        hashes[name] = hashlib.sha256(content).hexdigest()
    for name in (
        "jobs.py",
        "worker.py",
        "adapter.py",
        "abstention_adapter.py",
        "structured.py",
        "evidence_check.py",
    ):
        content = Path(__file__).with_name(name).read_bytes()
        (sources / name).write_bytes(content)
        hashes[f"web/{name}"] = hashlib.sha256(content).hexdigest()
    atomic_json(directory / "source-sha256.json", hashes)
    model = None
    if job["backend"] in {"model", "lora", "lora-json", "lora-v2", "lora-v2-json"}:
        from logmind.local_model import LocalModel, read_config
        from logmind.model_pipeline import model_run_manifest

        start = perf_counter()
        adapter = None
        if job["backend"] in {"lora-v2", "lora-v2-json"}:
            from logmind.web.abstention_adapter import load

            model, adapter = load(read_config(directory / "config.json"), directory.parents[3])
        elif job["backend"] in {"lora", "lora-json"}:
            from logmind.web.adapter import load

            model, adapter = load(read_config(directory / "config.json"), directory.parents[3])
        else:
            model = LocalModel(read_config(directory / "config.json"))
        if job["backend"] in {"lora-json", "lora-v2-json"}:
            from logmind.web.structured import StructuredRuntime

            model = StructuredRuntime(model)
        progress["model_load_seconds"] = perf_counter() - start
        manifest = model_run_manifest(model.config, model, checksum, "interactive")
        manifest.run_id = job["id"]
        if adapter:
            manifest.backend_id += (
                f"+abstention-lora-v2-epoch-{adapter['epoch']}"
                if adapter.get("experiment") == "abstention-lora-v2"
                else "+lora-epoch-2"
            )
            manifest.environment["selected_adapter"] = adapter
        if job["backend"] in {"lora-json", "lora-v2-json"}:
            manifest.backend_id += "+structured-json-v1"
            manifest.decoding_settings["structured_output"] = model.environment[
                "structured_decoder"
            ]
    else:
        manifest = RunManifest(
            run_id=job["id"],
            backend_id="rules",
            revision=hashes["rules.py"],
            tokenizer_revision=None,
            prompt_version="rules-v1-no-prompt",
            decoding_settings={},
            seed=0,
            dataset_sha256=checksum,
            environment={"python": platform.python_version(), "logmind": __version__},
        )
    manifest.environment.update(
        mode="web_interactive",
        scope="interactive_unscored",
        evidence_check=EVIDENCE_CHECK_VERSION,
        input_format="PromptInput JSONL",
        source_sha256=hashes,
    )
    atomic_json(directory / "run.json", manifest.model_dump())
    records, telemetry, assessments = [], [], []
    progress["phase"] = "running"
    atomic_json(directory / "progress.json", progress)
    for visible in inputs:
        progress["incident_id"] = visible.incident_id
        atomic_json(directory / "progress.json", progress)
        if model is not None:
            record, measurement = model.predict(visible, manifest)
        else:
            start = perf_counter()
            record = parse_response(
                rules.predict(visible).model_dump_json(), visible, manifest, 0.0
            )
            record.elapsed_seconds = perf_counter() - start
            measurement = {
                "incident_id": visible.incident_id,
                "elapsed_seconds": record.elapsed_seconds,
                "input_tokens": None,
                "output_tokens": None,
                "peak_rss_bytes": None,
                "gpu_peak_allocated_bytes": None,
                "gpu_peak_reserved_bytes": None,
                "inference_error": None,
            }
        assessments.append(assess(visible, record))
        records.append(record)
        telemetry.append(measurement)
        # Atomic snapshots preserve completed records when cancellation kills the process.
        temporary = directory / "records.jsonl.tmp"
        write_jsonl(temporary, records)
        temporary.replace(directory / "records.jsonl")
        temporary = directory / "telemetry.jsonl.tmp"
        temporary.write_text("".join(json.dumps(item) + "\n" for item in telemetry))
        temporary.replace(directory / "telemetry.jsonl")
        temporary = directory / "assessments.jsonl.tmp"
        temporary.write_text("".join(json.dumps(item) + "\n" for item in assessments))
        temporary.replace(directory / "assessments.jsonl")
        progress["completed"] = len(records)
        atomic_json(directory / "progress.json", progress)
        if measurement["inference_error"]:
            raise RuntimeError(measurement["inference_error"])
    progress["phase"] = "completed"
    progress["finished_at"] = datetime.now(UTC).isoformat()
    atomic_json(directory / "progress.json", progress)


if __name__ == "__main__":
    output = Path(sys.argv[1])
    try:
        run(output)
    except Exception as error:
        progress = read_object(output / "progress.json")
        progress.update(phase="failed", error=f"{type(error).__name__}: {error}")
        progress["finished_at"] = datetime.now(UTC).isoformat()
        atomic_json(output / "progress.json", progress)
        traceback.print_exc()
        sys.exit(1)
