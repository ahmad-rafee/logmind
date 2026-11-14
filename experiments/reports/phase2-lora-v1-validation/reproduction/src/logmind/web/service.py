"""Read-only workspace adapter. Diagnosis and scoring belong to the existing core."""

import importlib.metadata
import json
import tempfile
from pathlib import Path

from logmind import __version__
from logmind.freezing import verify_frozen
from logmind.jsonl import read_incidents, read_jsonl
from logmind.schemas import Incident, PromptInput

# Published in experiments/PHASE0_REPORT.md; never trust a replaced local manifest alone.
PHASE0_DATASET_SHA256 = "c60c7ebcdbcee390c571627dc1e2b444eb380e6197f64304eb42bc3d17b04d87"
MAX_IMPORT_BYTES = 1024 * 1024
MAX_IMPORT_RECORDS = 200


def summary(incident: Incident | PromptInput) -> dict:
    if isinstance(incident, PromptInput):
        return {
            "id": incident.incident_id,
            "scenario_id": None,
            "split": None,
            "source": "supplied",
            "variant_tags": [],
            "observation_count": len(incident.observations),
        }
    return {
        "id": incident.id,
        "scenario_id": incident.scenario_id,
        "split": incident.split,
        "source": incident.source,
        "variant_tags": incident.variant_tags,
        "observation_count": len(incident.observations),
    }


def visible_input(incident: Incident | PromptInput) -> dict:
    """The sole input shape for the later diagnosis adapter: no gold fields."""
    visible = incident.to_prompt_input() if isinstance(incident, Incident) else incident
    return visible.model_dump()


def evaluation_labels(incident: Incident | PromptInput) -> dict | None:
    if isinstance(incident, PromptInput):
        return None
    return incident.model_dump(include={"category", "root_cause", "evidence", "expected_actions"})


def validate_import(content: bytes, contract: str) -> dict:
    """Use core readers for schemas, reference checks, duplicates, and split isolation."""
    if len(content) > MAX_IMPORT_BYTES:
        raise ValueError("Import exceeds the 1 MiB limit")
    text = content.decode("utf-8")
    if not text.strip():
        raise ValueError("Import must contain at least one JSON object")
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        pass  # Multiple JSONL objects are checked with physical line numbers below.
    else:
        if not isinstance(value, dict):
            raise ValueError("Use a JSON object or JSONL objects, not an array or scalar")
        text = json.dumps(value, ensure_ascii=False) + "\n"
    # Count physical file lines, not Unicode separators that may occur inside JSON strings.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.count("\n") + int(not text.endswith("\n")) > MAX_IMPORT_RECORDS:
        raise ValueError(f"Import exceeds the {MAX_IMPORT_RECORDS}-record limit")
    with tempfile.TemporaryDirectory(prefix="logmind-import-") as temporary:
        path = Path(temporary) / "import.jsonl"
        path.write_text(text, encoding="utf-8")
        try:
            if contract == "incident":
                records = read_incidents(path)
            elif contract == "input":
                records = list(read_jsonl(path, PromptInput))
                seen = set()
                for line, record in enumerate(records, 1):
                    if record.incident_id in seen:
                        raise ValueError(
                            f"import:{line}: duplicate incident ID: {record.incident_id}"
                        )
                    seen.add(record.incident_id)
            else:
                raise ValueError("Unknown import contract")
        except ValueError as error:
            raise ValueError(str(error).replace(str(path), "import")) from error
    return {
        "contract": contract,
        "items": [
            {
                "context": summary(record),
                "input": visible_input(record),
                "evaluation": evaluation_labels(record),
            }
            for record in records
        ],
    }


class Workspace:
    def __init__(self, project: Path):
        self.project = project.resolve()

    def status(self) -> dict:
        """Read metadata without importing Torch, loading models, or exposing gold data."""
        packages = {}
        for package in ("torch", "transformers", "psutil"):
            try:
                packages[package] = importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError:
                packages[package] = None
        return {
            "version": __version__,
            "mode": "local",
            "rules": "available",
            "model_runtime_installed": all(packages.values()),
            "model_packages": packages,
            "model_readiness": "Cache and device availability are not checked at startup.",
            "implemented": [
                "workspace",
                "incidents",
                "import",
                "diagnosis",
                "comparison",
                "review",
            ],
            "import_limits": {"bytes": MAX_IMPORT_BYTES, "records": MAX_IMPORT_RECORDS},
        }

    def incidents(self, split: str) -> list[Incident]:
        if split not in {"train", "validation", "test"}:
            raise ValueError("Choose train, validation, or test")
        directory = self.project / "data/frozen/v1"
        verify_frozen(directory, expected_sha256=PHASE0_DATASET_SHA256)
        return read_incidents(directory / f"{split}.jsonl")

    def dataset(self) -> dict:
        """Only report published counts after verifying data and reproduction artifacts."""
        try:
            manifest = verify_frozen(
                self.project / "data/frozen/v1", expected_sha256=PHASE0_DATASET_SHA256
            )
        except (OSError, ValueError) as error:
            return {"verified": False, "error": str(error), "counts": None}
        return {
            "verified": True,
            "error": None,
            "version": manifest.dataset_version,
            "manifest_sha256": PHASE0_DATASET_SHA256,
            "counts": {
                "incidents": manifest.candidate.records,
                "scenarios": manifest.candidate.scenarios,
                "splits": manifest.candidate.records_by_split,
            },
        }
