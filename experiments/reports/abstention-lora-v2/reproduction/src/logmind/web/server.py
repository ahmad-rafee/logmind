"""Loopback-only entry point; web dependencies are loaded only on explicit startup."""

import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the local LogMind workbench")
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="LogMind checkout root")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--kubeconfig", type=Path, help="Opt in to read-only cluster collection")
    parser.add_argument("--kube-context", help="Explicit kubeconfig context for the showcase")
    args = parser.parse_args()
    if bool(args.kubeconfig) != bool(args.kube_context):
        parser.error("Supply both --kubeconfig and --kube-context, or neither")
    try:
        import uvicorn

        from logmind.web.app import create_app
    except ModuleNotFoundError as error:
        parser.exit(1, f"Web runtime unavailable ({error}). Install with: uv sync --extra web\n")
    uvicorn.run(
        create_app(args.project, kubeconfig=args.kubeconfig, kube_context=args.kube_context),
        host="127.0.0.1",
        port=args.port,
        workers=1,
    )


if __name__ == "__main__":
    main()
