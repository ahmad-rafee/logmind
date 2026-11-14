"""Loopback-only entry point; web dependencies are loaded only on explicit startup."""

import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the local LogMind workbench")
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="LogMind checkout root")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        import uvicorn

        from logmind.web.app import create_app
    except ModuleNotFoundError as error:
        parser.exit(1, f"Web runtime unavailable ({error}). Install with: uv sync --extra web\n")
    uvicorn.run(create_app(args.project), host="127.0.0.1", port=args.port, workers=1)


if __name__ == "__main__":
    main()
