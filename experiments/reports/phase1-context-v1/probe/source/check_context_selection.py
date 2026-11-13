"""Train-derived GPU integration probe, not a quality evaluation or benchmark."""

import argparse
import json
from pathlib import Path

from logmind.context_selection import select_context
from logmind.freezing import verify_frozen
from logmind.jsonl import read_incidents, write_jsonl
from logmind.local_model import read_config
from logmind.model_pipeline import model_run_manifest
from logmind.phase1 import save, settings, sha
from logmind.phase1_prompts import experiment_messages, presentation_input
from logmind.phase1_runtime import PresentationModel
from logmind.schemas import Observation, PromptInput


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output
    if output.exists():
        raise ValueError("Choose a new probe output directory")
    project = Path(__file__).resolve().parents[1]
    if output.resolve().is_relative_to(project / "data") or output.resolve().is_relative_to(
        project / "experiments/reports"
    ):
        raise ValueError("Probe output must be separate from data and reports")
    config_path = project / "experiments/configs/phase1-context-v1.json"
    experiment = settings(config_path)
    dataset = project / "data/frozen/v1"
    verify_frozen(dataset, experiment["dataset_manifest_sha256"])
    model_path = project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    assert sha(model_path.read_bytes()) == experiment["model_config_sha256"]
    # Choose by ID, without category/gold selection. The augmentation is probe-only.
    base = min(read_incidents(dataset / "train.jsonl"), key=lambda i: i.id).to_prompt_input()
    existing = {o.id for o in base.observations}
    probe = [
        Observation(
            id=f"context-probe-{n}",
            kind="log",
            text=f"Routine heartbeat marker {n}.",
            details={"source": "selector_integration_probe"},
        )
        for n in range(8)
    ]
    assert not (existing & {o.id for o in probe})
    visible = PromptInput(incident_id=base.incident_id, observations=[*base.observations, *probe])
    selection = select_context(visible)
    assert {f"context-probe-{n}" for n in range(1, 7)}.isdisjoint(
        {o.id for o in selection.visible.observations}
    )
    output.mkdir(parents=True)
    (output / "model-config.json").write_bytes(model_path.read_bytes())
    (output / "experiment.json").write_bytes(config_path.read_bytes())
    write_jsonl(output / "base-train-input.jsonl", [base])
    save(output / "selection.json", selection.model_dump())
    source = output / "source"
    source.mkdir()
    sources = {}
    for path in [Path(__file__), *(project / "src/logmind").glob("*.py")]:
        content = path.read_bytes()
        (source / path.name).write_bytes(content)
        sources[path.name] = sha(content)
    arms = ("zero-shot-v1", "selected-zero-shot-v1")
    for arm in arms:
        path = output / arm
        path.mkdir()
        actual, _ = presentation_input(visible, arm)
        write_jsonl(path / "inputs.jsonl", [actual])
        save(path / "messages.json", experiment_messages(visible, arm))
    save(
        output / "plan.json",
        {
            "scope": "augmented-train-integration-only",
            "base_train_incident_id": base.incident_id,
            "augmentation": (
                "Eight routine log observations in one separate stream; boundaries retained "
                "and six interior observations dropped. Not frozen data or a quality comparison."
            ),
            "source_sha256": sources,
            "experiment_sha256": sha(config_path.read_bytes()),
            "model_config_sha256": sha(model_path.read_bytes()),
        },
    )
    save(output / "progress.json", {"status": "loading"})
    try:
        model = PresentationModel(read_config(model_path))
        measurements = {}
        for arm in arms:
            path = output / arm
            run = model_run_manifest(
                read_config(model_path), model, sha((path / "inputs.jsonl").read_bytes()), "train"
            )
            run.run_id += "-context-integration-" + arm
            run.prompt_version = arm
            run.decoding_settings["prompt_version"] = arm
            run.environment.update(
                scope="augmented-train-integration-only",
                context_selector_source_sha256=sources["context_selection.py"],
            )
            record, measurement = model.predict(visible, run, arm)
            write_jsonl(path / "records.jsonl", [record])
            save(path / "telemetry.json", measurement)
            measurements[arm] = measurement
            if measurement["inference_error"]:
                raise RuntimeError(measurement["inference_error"])
        full = measurements[arms[0]]["input_tokens"]
        reduced = measurements[arms[1]]["input_tokens"]
        assert reduced < full
        save(
            output / "summary.json",
            {
                "scope": "augmented-train-integration-only",
                "full_input_tokens": full,
                "selected_input_tokens": reduced,
                "dropped_probe_observations": 6,
                "quality_metrics": None,
                "latency_benchmark": False,
            },
        )
        save(output / "progress.json", {"status": "complete"})
        print(json.dumps({"full_input_tokens": full, "selected_input_tokens": reduced}))
    except (Exception, KeyboardInterrupt) as error:
        save(output / "progress.json", {"status": "failed", "error": str(error)})
        raise


if __name__ == "__main__":
    main()
