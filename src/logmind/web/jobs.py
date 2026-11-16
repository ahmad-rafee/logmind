"""Local single-worker jobs and persistent artifacts; no model imports in the server."""

import fcntl
import hashlib
import importlib.metadata
import json
import subprocess
import sys
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from logmind.jsonl import read_jsonl, write_jsonl
from logmind.schemas import PredictionRecord, PromptInput, StrictModel

CONFIG_SHA256 = "63f3140f1dfdff742c21abd2baa2b304d3dc9259140953372284a9c63dd50040"
STRUCTURED_OUTPUT_TOKENS = 2048
TERMINAL = {"completed", "failed", "cancelled", "interrupted"}
EXPORTS = {
    "job.json",
    "progress.json",
    "inputs.jsonl",
    "records.jsonl",
    "assessments.jsonl",
    "telemetry.jsonl",
    "run.json",
    "config.json",
    "source-sha256.json",
    "worker.log",
    "predictions-valid-only.jsonl",
}


class DiagnosisRequest(StrictModel):
    backend: Literal["rules", "model", "lora", "lora-json", "lora-v2", "lora-v2-json"]
    inputs: Annotated[list[PromptInput], Field(min_length=1, max_length=200)]

    @model_validator(mode="after")
    def unique_inputs(self):
        ids = [item.incident_id for item in self.inputs]
        if len(ids) != len(set(ids)):
            raise ValueError("Diagnosis incident IDs must be unique")
        return self


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def read_object(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def pinned_config(project: Path) -> bytes:
    content = (project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json").read_bytes()
    if hashlib.sha256(content).hexdigest() != CONFIG_SHA256:
        raise ValueError("Model configuration differs from the published Phase 0 pin")
    return content


def model_availability(project: Path) -> dict:
    packages = {}
    for name in ("torch", "transformers", "psutil", "huggingface-hub"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    try:
        config = json.loads(pinned_config(project))
    except (OSError, ValueError) as error:
        return {"state": "unavailable", "message": str(error), "packages": packages}
    if not all(packages.values()):
        return {
            "state": "unavailable",
            "packages": packages,
            "message": "Model runtime missing. Start with both --extra web --extra model.",
        }
    # This small cache lookup imports neither Torch nor Transformers and never downloads.
    from huggingface_hub import try_to_load_from_cache

    def cached_path(name, revision):
        result = try_to_load_from_cache(config["model_id"], name, revision=revision)
        return Path(result) if isinstance(result, str) and Path(result).is_file() else None

    weights = cached_path("model.safetensors", config["revision"])
    index = cached_path("model.safetensors.index.json", config["revision"])
    if weights is None and index is not None:
        try:
            shards = set(json.loads(index.read_text())["weight_map"].values())
            weights = (
                index
                if shards and all(cached_path(name, config["revision"]) for name in shards)
                else None
            )
        except (OSError, ValueError, KeyError, TypeError):
            weights = None
    cached = weights is not None and all(
        cached_path(name, revision) is not None
        for name, revision in (
            ("config.json", config["revision"]),
            ("tokenizer.json", config["tokenizer_revision"]),
            ("tokenizer_config.json", config["tokenizer_revision"]),
        )
    )
    return {
        "state": "ready_to_load" if cached else "not_cached",
        "message": (
            "Runtime and pinned cache found; device readiness is checked during loading."
            if cached
            else "Pinned files are not cached. Run make download-model first."
        ),
        "packages": packages,
        "config": config,
    }


class BusyError(ValueError):
    pass


class JobManager:
    def __init__(self, project: Path):
        self.project = project.resolve()
        self.root = self.project / "experiments/runs/web"
        self.mutex = threading.RLock()
        self.process = None
        self.active_id = None

    def directory(self, identifier: str) -> Path:
        if str(UUID(identifier)) != identifier:
            raise ValueError("Invalid run ID")
        directory = self.root / identifier
        if not (directory / "job.json").is_file():
            raise FileNotFoundError("Run not found")
        return directory

    def _refresh(self):
        if self.process is None or self.process.poll() is None:
            return
        directory = self.directory(self.active_id)
        job = read_object(directory / "job.json")
        progress = read_object(directory / "progress.json")
        cancelled = job["status"] == "cancelling"
        job.update(
            status="cancelled"
            if cancelled
            else ("completed" if self.process.returncode == 0 else "failed"),
            error=progress.get("error")
            or (
                f"Worker exited with code {self.process.returncode}"
                if self.process.returncode and not cancelled
                else None
            ),
            finished_at=progress.get("finished_at") or datetime.now(UTC).isoformat(),
        )
        atomic_json(directory / "job.json", job)
        self.process = self.active_id = None

    def busy(self) -> str | None:
        with self.mutex:
            self._refresh()
            if not self.root.exists():
                return None
            with (self.root / ".worker.lock").open("a+") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    lock.seek(0)
                    return lock.read().strip() or "another-server"
                return None

    def submit(self, request: DiagnosisRequest) -> dict:
        with self.mutex:
            self._refresh()
            if self.process is not None:
                raise BusyError("A diagnosis is already running; wait or cancel it first")
            self.root.mkdir(parents=True, exist_ok=True)
            with (self.root / ".worker.lock").open("a+") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as error:
                    raise BusyError(
                        "Another web worker is active; wait for it to finish"
                    ) from error
                identifier = str(uuid4())
                directory = self.root / identifier
                directory.mkdir()
                job = {
                    "id": identifier,
                    "backend": request.backend,
                    "status": "starting",
                    "created_at": datetime.now(UTC).isoformat(),
                    "finished_at": None,
                    "requested": len(request.inputs),
                    "error": None,
                }
                atomic_json(directory / "job.json", job)
                write_jsonl(directory / "inputs.jsonl", request.inputs)
                # Snapshot config failure as a failed run, rather than falling back to rules.
                try:
                    if request.backend in {"model", "lora", "lora-json", "lora-v2", "lora-v2-json"}:
                        config = pinned_config(self.project)
                        if request.backend in {"lora-json", "lora-v2-json"}:
                            settings = json.loads(config)
                            settings["max_new_tokens"] = STRUCTURED_OUTPUT_TOKENS
                            config = json.dumps(settings, indent=2).encode()
                        (directory / "config.json").write_bytes(config)
                    lock.seek(0)
                    lock.truncate()
                    lock.write(identifier)
                    lock.flush()
                    with (directory / "worker.log").open("wb") as log:
                        self.process = subprocess.Popen(
                            [sys.executable, "-m", "logmind.web.worker", str(directory)],
                            stdin=subprocess.DEVNULL,
                            stdout=log,
                            stderr=log,
                            pass_fds=(lock.fileno(),),
                        )
                    self.active_id = identifier
                except (OSError, ValueError) as error:
                    job.update(
                        status="failed", error=str(error), finished_at=datetime.now(UTC).isoformat()
                    )
                    atomic_json(directory / "job.json", job)
                # The child retains the flock descriptor until exit, even if the server dies.
            return self.get(identifier)

    def get(self, identifier: str) -> dict:
        with self.mutex:
            self._refresh()
            directory = self.directory(identifier)
            job = read_object(directory / "job.json")
            progress = read_object(directory / "progress.json")
            if job["status"] not in TERMINAL:
                if self.active_id == identifier or self.busy() == identifier:
                    if job["status"] != "cancelling":
                        phase = progress.get("phase", "starting")
                        job["status"] = "finishing" if phase in TERMINAL else phase
                else:
                    status = "cancelled" if job["status"] == "cancelling" else progress.get("phase")
                    if status not in TERMINAL:
                        status = "interrupted"
                    job.update(
                        status=status,
                        error=progress.get("error")
                        or (
                            "Server/worker stopped before completion"
                            if status == "interrupted"
                            else None
                        ),
                        finished_at=progress.get("finished_at")
                        or datetime.fromtimestamp(
                            (directory / "job.json").stat().st_mtime, UTC
                        ).isoformat(),
                    )
                    atomic_json(directory / "job.json", job)
            records = (
                list(read_jsonl(directory / "records.jsonl", PredictionRecord))
                if (directory / "records.jsonl").exists()
                else []
            )
            telemetry = (
                [
                    json.loads(line)
                    for line in (directory / "telemetry.jsonl").read_text().splitlines()
                ]
                if (directory / "telemetry.jsonl").exists()
                else []
            )
            from logmind.web.evidence_check import assess

            visible_inputs = list(read_jsonl(directory / "inputs.jsonl", PromptInput))
            by_id = {item.incident_id: item for item in visible_inputs}
            job.update(
                evidence_assessments=[
                    assess(by_id[record.incident_id], record) for record in records
                ],
                assessment_origin="current_application_check",
                completed=len(records),
                progress=progress,
                inputs=[
                    item.model_dump()
                    for item in read_jsonl(directory / "inputs.jsonl", PromptInput)
                ],
                records=[item.model_dump() for item in records],
                telemetry=telemetry,
                cancellable=self.active_id == identifier and self.process is not None,
                elapsed_seconds=(
                    datetime.fromisoformat(job["finished_at"])
                    if job["finished_at"]
                    else datetime.now(UTC)
                ).timestamp()
                - datetime.fromisoformat(job["created_at"]).timestamp(),
                exports=sorted(
                    name
                    for name in EXPORTS
                    if (directory / name).is_file() or name == "predictions-valid-only.jsonl"
                ),
            )
            return job

    def history(self) -> list[dict]:
        with self.mutex:
            self._refresh()
            paths = sorted(
                self.root.glob("*/job.json"), key=lambda path: path.stat().st_mtime, reverse=True
            )[:100]
            return [read_object(path) for path in paths]

    def cancel(self, identifier: str) -> dict:
        with self.mutex:
            self._refresh()
            if identifier != self.active_id or self.process is None:
                job = self.get(identifier)
                if job["status"] in TERMINAL:
                    return job
                raise BusyError("Cancel this run from the server process that started it")
            job = read_object(self.directory(identifier) / "job.json")
            job["status"] = "cancelling"
            atomic_json(self.directory(identifier) / "job.json", job)
            process = self.process
            process.terminate()

            def force_stop():
                if process.poll() is None:
                    process.kill()

            timer = threading.Timer(3, force_stop)
            timer.daemon = True
            timer.start()
            return self.get(identifier)

    def close(self):
        with self.mutex:
            self._refresh()
            if self.process is not None:
                process = self.process
                self.cancel(self.active_id)
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                self._refresh()
