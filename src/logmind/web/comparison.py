"""Pinned, read-only archive snapshots and separate validated review artifacts."""

import fcntl
import hashlib
import json
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from logmind import review
from logmind.freezing import verify_frozen
from logmind.jsonl import write_jsonl
from logmind.review import EDITABLE_FIELDS, CompletedReview, summarize_reviews
from logmind.schemas import Incident, PredictionRecord, StrictModel, Text
from logmind.web.jobs import atomic_json, read_object
from logmind.web.service import PHASE0_DATASET_SHA256, evaluation_labels, summary

ARCHIVE_SHA256 = "b0283eb6c34bd9401a2ae13d76cb074588f7fb4cc990ed5ffda5990f931202eb"
Backend = Literal["rules", "model"]
REPORTS = {
    "phase0-summary.json": "phase0-summary.json",
    "rules-metrics.json": "rules-test/metrics.json",
    "model-metrics.json": "model-test/metrics.json",
    "rules-review-summary.json": "rules-review-summary.json",
    "model-review-summary.json": "model-review-summary.json",
    "benchmark-summary.json": "benchmark/summary.json",
    "hardware.json": "hardware.json",
    "review-protocol.md": "preregistered-review-protocol.md",
}
REVIEW_EXPORTS = {"completed.jsonl", "summary.json", "sample.jsonl", "provenance.json"}


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class Archive:
    def __init__(self, project: Path):
        self.project = project

    def snapshot(self) -> dict[str, bytes]:
        """Read and hash exact bytes before parsing/presenting them; no stale trust cache."""
        frozen = verify_frozen(self.project / "data/frozen/v1", PHASE0_DATASET_SHA256)
        root = self.project / "experiments/reports/phase0"
        index = (root / "SHA256SUMS").read_bytes()
        if sha(index) != ARCHIVE_SHA256:
            raise ValueError("Archive index differs from its published checksum pin")
        expected = {}
        for line in index.decode().splitlines():
            digest, name = line.split("  ", 1)
            path = PurePosixPath(name)
            if (
                path.is_absolute()
                or ".." in path.parts
                or path.as_posix() != name
                or name in expected
            ):
                raise ValueError("Unsafe or duplicate archive inventory path")
            expected[name] = digest
        payloads = {}
        for path in root.rglob("*"):
            if path.is_symlink():
                raise ValueError("Archive contains a symlink")
            if not path.is_file() or path.name == "SHA256SUMS" and path.parent == root:
                continue
            name = path.relative_to(root).as_posix()
            content = path.read_bytes()
            if name not in expected or sha(content) != expected[name]:
                raise ValueError(f"Archive checksum/inventory mismatch: {name}")
            payloads[name] = content
        if set(payloads) != set(expected):
            raise ValueError("Archive inventory is incomplete")
        if (
            sha(payloads["reproduction/data/frozen/v1/test.jsonl"])
            != frozen.candidate.files["test.jsonl"].sha256
        ):
            raise ValueError("Archived comparison inputs differ from frozen test data")
        return payloads

    @staticmethod
    def json(data: dict[str, bytes], name: str):
        return json.loads(data[name])

    @staticmethod
    def rows(data: dict[str, bytes], name: str):
        return [json.loads(line) for line in data[name].splitlines()]

    def overview(self, data: dict[str, bytes]) -> dict:
        return {
            "integrity": {
                "verified": True,
                "verified_at": datetime.now(UTC).isoformat(),
                "archive_index_sha256": ARCHIVE_SHA256,
                "frozen_manifest_sha256": PHASE0_DATASET_SHA256,
                "files": len(data),
            },
            "metrics": {
                backend: self.json(data, f"{backend}-test/metrics.json")
                for backend in ("rules", "model")
            },
            "reviews": {
                backend: self.json(data, f"{backend}-review-summary.json")
                for backend in ("rules", "model")
            },
            "benchmark": self.json(data, "benchmark/summary.json"),
            "hardware": self.json(data, "hardware.json"),
            "review_method": self.json(data, "phase0-summary.json")["review_method"],
            "reports": list(REPORTS),
        }

    def inputs(self, data):
        return [
            Incident.model_validate_json(line)
            for line in data["reproduction/data/frozen/v1/test.jsonl"].splitlines()
        ]

    def records(self, data, backend):
        return {
            row.incident_id: row
            for row in (
                PredictionRecord.model_validate_json(line)
                for line in data[f"{backend}-test/records.jsonl"].splitlines()
            )
        }

    def incident(self, data, identifier):
        incident = next((row for row in self.inputs(data) if row.id == identifier), None)
        if incident is None:
            raise FileNotFoundError("Comparison incident not found")
        reviews = {}
        for backend in ("rules", "model"):
            reviews[backend] = next(
                (
                    row
                    for row in self.rows(data, f"{backend}-review-completed.jsonl")
                    if row["incident_id"] == identifier
                ),
                None,
            )
        return {
            "context": summary(incident),
            "input": incident.to_prompt_input().model_dump(),
            "gold": evaluation_labels(incident),
            "records": {
                backend: self.records(data, backend)[identifier].model_dump()
                for backend in ("rules", "model")
            },
            "reviews": reviews,
        }


class ReviewRatings(StrictModel):
    support_rating: Literal["supported", "partially_supported", "unsupported"] | None = None
    unsupported_factual_claim: bool | None = None
    recommendations_relevant: bool | None = None
    recommendations_safe: bool | None = None
    reviewer: Text | None = None
    reviewer_type: Literal["agent", "human"] | None = None
    review_date: Text | None = None
    notes: Text | None = None


class CreateReview(StrictModel):
    backend: Backend
    seed: Literal["blank", "published_agent"] = "blank"


class ReviewUpdate(StrictModel):
    incident_id: Text
    ratings: ReviewRatings


class Revision(StrictModel):
    revision: Annotated[int, Field(ge=0)]


class PatchReview(Revision):
    updates: Annotated[list[ReviewUpdate], Field(min_length=1, max_length=14)]

    @model_validator(mode="after")
    def unique_ids(self):
        ids = [item.incident_id for item in self.updates]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate review update IDs")
        return self


class RevisionConflict(ValueError):
    pass


class ReviewStore:
    def __init__(self, project: Path):
        self.root = project / "experiments/runs/reviews"

    @contextmanager
    def locked(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with (self.root / ".reviews.lock").open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def path(self, identifier):
        if str(UUID(identifier)) != identifier:
            raise ValueError("Invalid worksheet ID")
        path = self.root / identifier / "worksheet.json"
        if not path.is_file():
            raise FileNotFoundError("Worksheet not found")
        return path

    @staticmethod
    def rows(meta, data):
        sample = Archive.rows(data, f"{meta['backend']}-review-sample.jsonl")
        rows = []
        for original in sample:
            ratings = ReviewRatings.model_validate(
                meta["ratings"][original["incident_id"]]
            ).model_dump()
            rows.append({**original, **ratings})
        return rows

    def get(self, identifier, data):
        meta = read_object(self.path(identifier))
        rows = self.rows(meta, data)
        complete = 0
        for row in rows:
            try:
                CompletedReview.model_validate(row)
                complete += 1
            except ValueError:
                pass
        validated = meta.get("validated")
        if validated and validated["revision"] != meta["revision"]:
            validated = None
        return {
            "id": meta["id"],
            "backend": meta["backend"],
            "seed": meta["seed"],
            "revision": meta["revision"],
            "rows": rows,
            "completed_rows": complete,
            "required_rows": len(rows),
            "summary": validated["summary"] if validated else None,
            "validated_export": validated["id"] if validated else None,
            "snapshots": list(meta["snapshots"]),
            "reviewed_hallucination_rate": validated["summary"]["reviewed_hallucination_rate"]
            if validated
            else None,
        }

    def history(self):
        paths = sorted(
            self.root.glob("*/worksheet.json"), key=lambda path: path.stat().st_mtime, reverse=True
        )[:100]
        return [
            {key: meta[key] for key in ("id", "backend", "seed", "revision", "created_at")}
            for meta in (read_object(path) for path in paths)
        ]

    def create(self, request, data):
        with self.locked():
            identifier = str(uuid4())
            directory = self.root / identifier
            directory.mkdir()
            suffix = "completed" if request.seed == "published_agent" else "sample"
            rows = Archive.rows(data, f"{request.backend}-review-{suffix}.jsonl")
            meta = {
                "id": identifier,
                "backend": request.backend,
                "seed": request.seed,
                "revision": 0,
                "created_at": datetime.now(UTC).isoformat(),
                "archive_index_sha256": ARCHIVE_SHA256,
                "ratings": {
                    row["incident_id"]: {key: row.get(key) for key in EDITABLE_FIELDS}
                    for row in rows
                },
                "validated": None,
                "snapshots": {},
            }
            atomic_json(directory / "worksheet.json", meta)
            return self.get(identifier, data)

    @staticmethod
    def check_revision(meta, expected):
        if meta["revision"] != expected:
            raise RevisionConflict(
                "Worksheet changed in another tab; discard local edits and reload"
            )

    def patch(self, identifier, request, data):
        with self.locked():
            path = self.path(identifier)
            meta = read_object(path)
            self.check_revision(meta, request.revision)
            for update in request.updates:
                if update.incident_id not in meta["ratings"]:
                    raise ValueError(
                        "Review updates must belong to the unchanged preregistered sample"
                    )
                meta["ratings"][update.incident_id].update(
                    update.ratings.model_dump(exclude_unset=True)
                )
            meta["revision"] += 1
            meta["validated"] = None
            atomic_json(path, meta)
            return self.get(identifier, data)

    def validate(self, identifier, request, data):
        with self.locked():
            path = self.path(identifier)
            meta = read_object(path)
            self.check_revision(meta, request.revision)
            rows = [CompletedReview.model_validate(row) for row in self.rows(meta, data)]
            export_id = str(uuid4())
            exports = path.parent / "exports"
            exports.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".review-", dir=exports) as temporary:
                staging = Path(temporary) / "validated"
                staging.mkdir()
                sample = staging / "sample.jsonl"
                sample.write_bytes(data[f"{meta['backend']}-review-sample.jsonl"])
                write_jsonl(staging / "completed.jsonl", rows)
                result = summarize_reviews(sample, staging / "completed.jsonl")
                atomic_json(staging / "summary.json", result)
                atomic_json(
                    staging / "provenance.json",
                    {
                        "worksheet_id": identifier,
                        "export_id": export_id,
                        "revision": meta["revision"],
                        "backend": meta["backend"],
                        "seed": meta["seed"],
                        "validated_at": datetime.now(UTC).isoformat(),
                        "archive_index_sha256": ARCHIVE_SHA256,
                        "frozen_manifest_sha256": PHASE0_DATASET_SHA256,
                        "validator_sha256": sha(Path(review.__file__).read_bytes()),
                    },
                )
                hashes = {name: sha((staging / name).read_bytes()) for name in REVIEW_EXPORTS}
                staging.rename(exports / export_id)
            meta["snapshots"][export_id] = hashes
            meta["validated"] = {"id": export_id, "revision": meta["revision"], "summary": result}
            atomic_json(path, meta)
            return self.get(identifier, data)

    def export(self, identifier, export_id, name, data):
        self.get(identifier, data)
        meta = read_object(self.path(identifier))
        if name not in REVIEW_EXPORTS or export_id not in meta["snapshots"]:
            raise FileNotFoundError("Validated review artifact not found")
        content = (self.path(identifier).parent / "exports" / export_id / name).read_bytes()
        if sha(content) != meta["snapshots"][export_id][name]:
            raise ValueError("Validated review artifact checksum mismatch")
        return content
