"""HTTP and static asset boundary for the optional local workbench."""

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from logmind.schemas import Category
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
    app = FastAPI(title="LogMind local workbench", docs_url=None, redoc_url=None)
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
        origin = request.headers.get("origin")
        if origin is not None and origin != f"{request.url.scheme}://{request.headers['host']}":
            raise HTTPException(403, "Import must originate from this local workspace")
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > MAX_IMPORT_BYTES:
                raise HTTPException(413, "Import exceeds the 1 MiB limit")
            content.extend(chunk)
        try:
            return await run_in_threadpool(validate_import, bytes(content), contract)
        except (ValueError, RecursionError) as error:
            raise HTTPException(422, str(error)) from error

    app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")
    return app
