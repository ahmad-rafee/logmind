"""HTTP and static asset boundary for the optional local workbench."""

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from logmind.schemas import Category
from logmind.web.jobs import EXPORTS, BusyError, DiagnosisRequest, JobManager, model_availability
from logmind.web.service import (
    MAX_IMPORT_BYTES,
    Workspace,
    evaluation_labels,
    summary,
    validate_import,
    visible_input,
)

ASSETS = Path(__file__).with_name("static")
Split = Literal["train", "validation", "test"]


def create_app(project: Path | None = None) -> FastAPI:
    workspace = Workspace(project or Path.cwd())
    jobs = JobManager(workspace.project)

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            await run_in_threadpool(jobs.close)

    app = FastAPI(title="LogMind local workbench", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.jobs = jobs
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def response_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'"
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(ASSETS / "index.html")

    @app.get("/api/status")
    def status():
        return workspace.status()

    @app.get("/api/dataset")
    def dataset():
        return workspace.dataset()

    def frozen_records(split: str):
        try:
            return workspace.incidents(split)
        except (OSError, ValueError) as error:
            raise HTTPException(503, f"Frozen dataset unavailable: {error}") from error

    def find_incident(incident_id: str, split: str):
        for incident in frozen_records(split):
            if incident.id == incident_id:
                return incident
        raise HTTPException(404, "Incident not found in the selected split")

    @app.get("/api/incidents")
    def incidents(
        split: Split = "validation",
        scenario: str | None = None,
        category: Category | None = None,
        variant: str | None = None,
    ):
        records = frozen_records(split)
        matches = [
            record
            for record in records
            if (scenario is None or record.scenario_id == scenario)
            and (category is None or record.category == category)
            and (variant is None or variant in record.variant_tags)
        ]
        return {
            "split": split,
            "items": [summary(record) for record in matches],
            "total": len(records),
            "facets": {
                "scenarios": sorted({record.scenario_id for record in records}),
                "variants": sorted({tag for record in records for tag in record.variant_tags}),
            },
            "evaluation_facets": {"categories": sorted({record.category for record in records})},
        }

    @app.get("/api/incidents/{incident_id}")
    def incident_input(incident_id: str, split: Split = "validation"):
        incident = find_incident(incident_id, split)
        return {"context": summary(incident), "input": visible_input(incident)}

    @app.get("/api/incidents/{incident_id}/gold")
    def incident_gold(incident_id: str, split: Split = "validation"):
        return {"evaluation": evaluation_labels(find_incident(incident_id, split))}

    @app.post("/api/import/validate")
    async def import_incidents(
        request: Request, contract: Literal["incident", "input"] = "incident"
    ):
        content = await bounded_body(request)
        try:
            return await run_in_threadpool(validate_import, content, contract)
        except (ValueError, RecursionError) as error:
            raise HTTPException(422, str(error)) from error

    async def bounded_body(request: Request) -> bytes:
        origin = request.headers.get("origin")
        if origin is not None and origin != f"{request.url.scheme}://{request.headers['host']}":
            raise HTTPException(403, "Request must originate from this local workspace")
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > MAX_IMPORT_BYTES:
                raise HTTPException(413, "Request exceeds the 1 MiB limit")
            content.extend(chunk)
        return bytes(content)

    @app.get("/api/diagnosis/status")
    def diagnosis_status():
        return {"active_id": jobs.busy(), "model": model_availability(workspace.project)}

    @app.post("/api/diagnosis/jobs", status_code=202)
    async def start_diagnosis(request: Request):
        content = await bounded_body(request)
        try:
            payload = DiagnosisRequest.model_validate_json(content)
        except (ValueError, RecursionError) as error:
            raise HTTPException(422, str(error)) from error
        try:
            return await run_in_threadpool(jobs.submit, payload)
        except BusyError as error:
            raise HTTPException(409, str(error)) from error
        except OSError as error:
            raise HTTPException(503, f"Unable to save/start this local run: {error}") from error

    @app.get("/api/diagnosis/jobs")
    def list_diagnoses():
        return {"items": jobs.history()}

    def get_job(identifier: str):
        try:
            return jobs.get(identifier)
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(404, "Run not found") from error

    @app.get("/api/diagnosis/jobs/{identifier}")
    def diagnosis(identifier: str):
        return get_job(identifier)

    @app.post("/api/diagnosis/jobs/{identifier}/cancel")
    async def cancel_diagnosis(identifier: str, request: Request):
        await bounded_body(request)
        get_job(identifier)
        try:
            return await run_in_threadpool(jobs.cancel, identifier)
        except BusyError as error:
            raise HTTPException(409, str(error)) from error

    @app.get("/api/diagnosis/jobs/{identifier}/export/{name}")
    def export_diagnosis(identifier: str, name: str):
        job = get_job(identifier)
        if name not in EXPORTS:
            raise HTTPException(404, "Artifact not found")
        if name == "predictions-valid-only.jsonl":
            content = "".join(
                json.dumps(record["prediction"], ensure_ascii=False) + "\n"
                for record in job["records"]
                if record["prediction"] is not None
                and not (
                    record["parse_errors"] or record["schema_errors"] or record["reference_errors"]
                )
            ).encode()
        else:
            path = jobs.directory(identifier) / name
            if not path.is_file():
                raise HTTPException(404, "Artifact not available for this run")
            content = path.read_bytes()
        media_type = (
            "application/x-ndjson"
            if name.endswith(".jsonl")
            else "application/json"
            if name.endswith(".json")
            else "text/plain"
        )
        return Response(
            content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )

    app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")
    return app
