"""HTTP and static asset boundary for the optional local workbench."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from logmind.web.service import Workspace

ASSETS = Path(__file__).with_name("static")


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

    app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")
    return app
