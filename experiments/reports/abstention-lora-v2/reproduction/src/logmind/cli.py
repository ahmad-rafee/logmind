"""Command-line entry points for the implemented Phase 0 contracts."""

import json
from pathlib import Path
from subprocess import CalledProcessError
from typing import Annotated

import typer

from logmind import __version__
from logmind.freezing import freeze_dataset, verify_frozen
from logmind.generation import generate_dataset
from logmind.jsonl import read_incidents, read_jsonl
from logmind.pipeline import evaluate_files, run_rules
from logmind.schemas import (
    DatasetManifest,
    FrozenDatasetManifest,
    Incident,
    Prediction,
    PredictionRecord,
    PromptInput,
    RunManifest,
)

app = typer.Typer(no_args_is_help=True)


@app.command()
def phase2_final_lock(output: Annotated[Path, typer.Option()]):
    """Lock the validation-selected adapter and final sources before test inference."""
    from logmind.phase2_final import create_lock

    try:
        result = create_lock(Path.cwd(), output)
    except (OSError, ValueError, ImportError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(f"Locked selected epoch {result['selected_epoch']}; no inference.")


@app.command()
def phase2_final_run(
    output: Annotated[Path, typer.Option()],
    lock: Annotated[Path, typer.Option()] = Path("experiments/configs/phase2-final-v1.json"),
):
    """Run locked test confirmation and repeated isolated base/adapter benchmarks."""
    from logmind.phase2_final import run

    try:
        run(Path.cwd(), output, lock)
    except (OSError, ValueError, RuntimeError, ImportError, CalledProcessError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error


@app.command()
def training_execution_lock(
    output: Annotated[Path, typer.Option(help="New execution-source lock JSON")],
) -> None:
    """Pin the tested runner and installed runtime before full-training gradients."""
    from logmind.training_runner import create_execution_lock

    try:
        result = create_execution_lock(Path.cwd(), output)
    except (OSError, ValueError, ImportError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(f"Locked {len(result['files'])} execution files. No training.")


@app.command()
def training_execution_verify(
    lock: Path = Path("experiments/configs/phase2-lora-execution-v1.json"),
) -> None:
    """Verify all runner, scientific-plan and runtime pins without loading weights."""
    from logmind.training_runner import verify_execution_lock

    try:
        verify_execution_lock(Path.cwd(), lock)
    except (OSError, ValueError, ImportError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo("Execution sources, scientific plan and installed runtime verified. No training.")


@app.command()
def training_run(
    output: Annotated[Path, typer.Option(help="New full-training/validation run directory")],
    lock: Annotated[Path, typer.Option()] = Path(
        "experiments/configs/phase2-lora-execution-v1.json"
    ),
) -> None:
    """Run the locked 3-epoch LoRA experiment and validation-only checkpoint selection."""
    from logmind.training_runner import run_training

    try:
        result = run_training(Path.cwd(), output, lock)
    except (OSError, ValueError, RuntimeError, ImportError, CalledProcessError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(
        f"Training/validation complete; selected epoch {result['selected_epoch']}. "
        "No test inference."
    )


@app.command()
def training_plan_lock(
    output: Annotated[Path, typer.Option(help="New immutable scientific-plan JSON")],
) -> None:
    """Fix training/validation/final-confirmation decisions; does not start training."""
    from logmind.training_plan import create_plan

    try:
        result = create_plan(Path.cwd(), output)
    except (OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(
        f"Locked {result['settings']['experiment_id']}; execution-source lock still required."
    )


@app.command()
def training_plan_verify(
    plan: Path = Path("experiments/configs/phase2-lora-v1.json"),
) -> None:
    """Verify fixed scientific settings, reviewed supervision and preparation pins."""
    from logmind.training_plan import verify_plan

    try:
        verify_plan(Path.cwd(), plan)
    except (OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo("Training plan and all preparation/data/review pins verified. No training.")


@app.command()
def training_target_audit(
    output: Annotated[Path, typer.Option(help="New train-target audit directory")],
) -> None:
    """Audit v2 supervision with the cached tokenizer; no model inference or training."""
    from logmind.training_targets import audit_targets

    try:
        result = audit_targets(Path.cwd(), output)
    except (OSError, ValueError, ImportError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(
        f"Audited {result['n']} targets; max completion {result['max_completion_tokens']} tokens."
    )


@app.command()
def training_memory_pilot(
    output: Annotated[Path, typer.Option(help="New train-only disposable pilot directory")],
) -> None:
    """Measure BF16 LoRA forward/backward/optimizer memory on the longest train sequence."""
    from logmind.training_pilot import run_pilot

    try:
        result = run_pilot(Path.cwd(), output)
    except (OSError, ValueError, RuntimeError, ImportError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(f"Pilot complete: {result['decision']}. No adapter checkpoint saved.")


@app.command()
def phase1_final_lock(
    output: Annotated[Path, typer.Option(help="New final-lock JSON path")],
) -> None:
    """Lock the candidate, sources and benchmark subset before test inference."""
    from logmind.phase1_final import create_lock

    try:
        lock = create_lock(Path.cwd(), output)
    except (OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(
        f"Locked {lock['candidate']}; {len(lock['benchmark_incident_ids'])} benchmark cases."
    )


@app.command()
def phase1_final_run(
    output: Annotated[Path, typer.Option(help="New confirmation/benchmark output directory")],
    lock: Annotated[Path, typer.Option()] = Path("experiments/configs/phase1-final-v1.json"),
) -> None:
    """Run locked test confirmation and three-repetition paired cold/warm benchmarks."""
    from logmind.phase1_final import run_final

    try:
        run_final(Path.cwd(), output, lock)
    except (OSError, ValueError, RuntimeError, CalledProcessError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo("Phase 1 confirmation and repeated benchmarks complete.")


@app.command()
def phase1_tokens(
    run: Annotated[Path, typer.Option(help="Existing prepared train/validation audit directory")],
) -> None:
    """Count exact cached-tokenizer input tokens on CPU without model inference."""
    from logmind.phase1_tokens import measure_tokens

    try:
        result = measure_tokens(run)
    except (OSError, ValueError, ImportError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(f"Counted tokens for {result['n']} {result['split']} inputs. No inference.")


@app.command()
def phase1_audit(
    output: Annotated[Path, typer.Option(help="New audited experiment directory")],
    dataset: Annotated[Path, typer.Option()] = Path("data/frozen/v1"),
    experiment: Annotated[Path, typer.Option()] = Path("experiments/configs/phase1-format-v1.json"),
    model_config: Annotated[Path, typer.Option()] = Path(
        "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    ),
    split: Annotated[
        str, typer.Option(help="train or validation; test is excluded")
    ] = "validation",
) -> None:
    """Audit configured presentations and selection on CPU, before any inference."""
    from logmind.phase1 import prepare

    try:
        plan, _ = prepare(dataset, output, experiment, model_config, split)
    except (OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(
        f"Audited {plan['n']} {split} inputs, {len(plan['variants'])} presentations. No inference."
    )


@app.command()
def phase1_run(
    output: Annotated[Path, typer.Option(help="New paired run directory")],
    dataset: Annotated[Path, typer.Option()] = Path("data/frozen/v1"),
    experiment: Annotated[Path, typer.Option()] = Path("experiments/configs/phase1-format-v1.json"),
    model_config: Annotated[Path, typer.Option()] = Path(
        "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    ),
    split: Annotated[
        str, typer.Option(help="train or validation; test is excluded")
    ] = "validation",
    smoke: Annotated[
        bool, typer.Option(help="Train-only seven-case stratified integration smoke")
    ] = False,
) -> None:
    """Compare the unchanged JSON prompt and grouped evidence on matched development inputs."""
    from logmind.phase1 import run_experiment

    try:
        result = run_experiment(dataset, output, experiment, model_config, split, smoke)
    except (OSError, ValueError, RuntimeError, ImportError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(f"Phase 1 paired run complete: {result['n_per_arm']} {split} inputs per arm.")


@app.command()
def review_summary(
    sample: Path,
    completed: Path,
    output: Annotated[Path, typer.Option(help="New review summary JSON")],
) -> None:
    """Validate the entire fixed review sample and compute its numerator/denominator."""
    from logmind.review import summarize_reviews

    report = summarize_reviews(sample, completed)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")
    typer.echo(
        f"Reviewed unsupported claims: {report['unsupported_factual_claims']}/"
        f"{report['reviewed_predictions']}; reviewers: {report['reviewers']}"
    )


@app.command()
def download_model(
    config: Annotated[Path, typer.Option()] = Path(
        "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    ),
) -> None:
    """Download exact public model/tokenizer revisions into the Hugging Face cache."""
    from huggingface_hub import snapshot_download

    from logmind.local_model import read_config

    settings = read_config(config)
    for revision in sorted({settings.revision, settings.tokenizer_revision}):
        path = snapshot_download(
            settings.model_id,
            revision=revision,
            max_workers=2,
            allow_patterns=["*.json", "*.safetensors", "merges.txt", "vocab.json", "LICENSE"],
        )
        typer.echo(path)


@app.command()
def predict_model(
    output: Annotated[Path, typer.Option(help="New model run directory")],
    dataset: Annotated[Path, typer.Option()] = Path("data/frozen/v1"),
    config: Annotated[Path, typer.Option()] = Path(
        "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    ),
    split: Annotated[str, typer.Option()] = "test",
) -> None:
    """Run the fixed zero-shot model without response repair or input truncation."""
    from logmind.model_pipeline import run_model

    metrics = run_model(dataset, output, config, split)
    typer.echo(
        f"Model {split}: N={metrics['n']}, accuracy={metrics['accuracy']:.3f}, "
        f"macro-F1={metrics['macro_f1_six_classes']:.3f}."
    )


@app.command()
def benchmark(
    output: Annotated[Path, typer.Option(help="New benchmark directory")],
    dataset: Annotated[Path, typer.Option()] = Path("data/frozen/v1"),
    config: Annotated[Path, typer.Option()] = Path(
        "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    ),
    repetitions: Annotated[int, typer.Option(min=3)] = 3,
) -> None:
    """Benchmark identical hash-selected inputs with fresh cold and warmed processes."""
    from logmind.benchmark import run_benchmark

    run_benchmark(dataset, output, config, repetitions)
    typer.echo(f"Benchmark complete: {output}")


@app.command()
def predict_rules(
    output: Annotated[Path, typer.Option(help="New run directory")],
    dataset: Annotated[Path, typer.Option(help="Verified frozen release")] = Path("data/frozen/v1"),
    split: Annotated[
        str, typer.Option(help="train, validation, or explicitly test")
    ] = "validation",
) -> None:
    """Run the CPU rules baseline, save raw records, metrics, and a review worksheet."""
    try:
        metrics = run_rules(dataset, output, split)
    except (OSError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(
        f"Rules {split}: N={metrics['n']}, accuracy={metrics['accuracy']:.3f}, "
        f"macro-F1={metrics['macro_f1_six_classes']:.3f}. Output: {output}"
    )


@app.command("evaluate")
def evaluate_command(
    incidents: Path,
    records: Path,
    output: Annotated[Path, typer.Option(help="New metrics JSON file")],
) -> None:
    """Score authoritative PredictionRecord JSONL, retaining invalid/missing outputs in N."""
    try:
        if output.exists():
            raise ValueError(f"{output}: already exists; choose a new output path")
        metrics, _ = evaluate_files(incidents, records)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(metrics, indent=2) + "\n")
    except (OSError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Evaluated {metrics['n']} incidents. Output: {output}")


@app.command()
def freeze(
    candidate: Annotated[Path, typer.Option(help="Candidate dataset directory")] = Path(
        "data/generated/v1-seed42"
    ),
    output: Annotated[Path, typer.Option(help="New frozen release directory")] = Path(
        "data/frozen/v1"
    ),
    templates: Annotated[Path, typer.Option(help="Reviewed baseline directory")] = Path(
        "data/scenarios/templates"
    ),
    project: Annotated[Path, typer.Option(help="Project source/dependency root")] = Path("."),
    dataset_version: Annotated[str, typer.Option(help="Frozen version label")] = "v1",
) -> None:
    """Audit candidate reproducibility and create a versioned frozen snapshot."""
    try:
        manifest = freeze_dataset(candidate, output, templates, project, dataset_version)
    except (OSError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(
        f"Frozen {manifest.dataset_version}: {manifest.candidate.records} records at {output}."
    )


@app.command()
def verify_dataset(
    path: Path,
    expected_sha256: Annotated[
        str | None, typer.Option(help="External manifest SHA-256 pin")
    ] = None,
) -> None:
    """Verify frozen data, split membership, provenance, and artifact checksums."""
    try:
        manifest = verify_frozen(path, expected_sha256)
    except (OSError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Verified frozen {manifest.dataset_version}: {manifest.candidate.records} records.")


@app.command()
def generate(
    output: Annotated[Path | None, typer.Option(help="Candidate output directory")] = None,
    seed: Annotated[int, typer.Option(help="Local random seed")] = 42,
    templates: Annotated[Path, typer.Option(help="42 reviewed baselines")] = Path(
        "data/scenarios/templates"
    ),
) -> None:
    """Generate 150 reproducible incidents, split files, and a checksum manifest."""
    output = output if output is not None else Path(f"data/generated/v1-seed{seed}")
    try:
        manifest = generate_dataset(templates, output, seed)
    except (OSError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(
        f"Generated {manifest.records} candidate incidents from {manifest.scenarios} scenarios."
    )
    typer.echo(f"Output: {output}; seed: {seed}; splits: {manifest.records_by_split}")


@app.command()
def version() -> None:
    """Print the installed package version."""
    typer.echo(__version__)


@app.command()
def validate_incidents(path: Path) -> None:
    """Validate incident schemas, evidence, IDs, and scenario split isolation."""
    try:
        records = read_incidents(path)
    except (OSError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Validated {len(records)} incidents.")


@app.command()
def validate_predictions(path: Path, incidents: Path) -> None:
    """Validate prediction JSONL and references against the supplied incidents."""
    try:
        inputs = {item.id: item.to_prompt_input() for item in read_incidents(incidents)}
        seen: set[str] = set()
        for line, prediction in enumerate(read_jsonl(path, Prediction), start=1):
            if prediction.incident_id not in inputs:
                raise ValueError(f"{path}:{line}: unknown incident: {prediction.incident_id}")
            if prediction.incident_id in seen:
                raise ValueError(f"{path}:{line}: duplicate prediction: {prediction.incident_id}")
            try:
                prediction.validate_against(inputs[prediction.incident_id])
            except ValueError as exc:
                raise ValueError(f"{path}:{line}: {exc}") from exc
            seen.add(prediction.incident_id)
        if not seen:
            raise ValueError(f"{path}: prediction file must contain at least one record")
    except (OSError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Validated {len(seen)} predictions (coverage {len(seen)}/{len(inputs)}).")


@app.command()
def export_schemas(output: Path) -> None:
    """Export JSON Schema contracts to a directory."""
    try:
        output.mkdir(parents=True, exist_ok=True)
        for schema in (
            Incident,
            PromptInput,
            Prediction,
            RunManifest,
            PredictionRecord,
            DatasetManifest,
            FrozenDatasetManifest,
        ):
            target = output / f"{schema.__name__}.schema.json"
            target.write_text(json.dumps(schema.model_json_schema(), indent=2) + "\n")
    except OSError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Exported schemas to {output}.")
