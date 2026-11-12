"""Read-only workspace adapter. Diagnosis and scoring belong to the existing core."""

import importlib.metadata
from pathlib import Path

from logmind import __version__
from logmind.freezing import verify_frozen

# Published in experiments/PHASE0_REPORT.md; never trust a replaced local manifest alone.
PHASE0_DATASET_SHA256 = "c60c7ebcdbcee390c571627dc1e2b444eb380e6197f64304eb42bc3d17b04d87"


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
            "implemented": ["workspace"],
        }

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
