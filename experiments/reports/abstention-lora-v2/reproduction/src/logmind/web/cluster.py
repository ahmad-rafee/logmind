"""Explicit, bounded, read-only kubectl collection; never expose kubeconfig contents."""

import json
import re
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from pydantic import Field

from logmind.schemas import Observation, PromptInput, StrictModel

Name = Annotated[str, Field(pattern=r"^[a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?$")]


class SnapshotRequest(StrictModel):
    namespace: Name
    pod: Name
    container: Name
    include_logs: bool = False


def redact(text: str) -> str:
    """Best effort only: the operator must review the preview before saving a job."""
    text = re.sub(
        r"-----BEGIN .*?PRIVATE KEY-----.*?(?:-----END .*?PRIVATE KEY-----|$)",
        "[REDACTED PRIVATE KEY]",
        text,
        flags=re.S,
    )
    text = re.sub(r"(?i)(bearer\s+)\S+", r"\1[REDACTED]", text)
    text = re.sub(r"(?i)(https?://)[^\s/@]+:[^\s/@]+@", r"\1[REDACTED]@", text)
    text = re.sub(
        r"(?i)([\w.-]*(?:password|passwd|token|secret|api[_-]?key)[\w.-]*[\"']?\s*[:=]\s*)"
        r"(?:\"[^\"]*\"|'[^']*'|[^\s,;}]+)",
        r"\1[REDACTED]",
        text,
    )
    text = re.sub(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b", "[REDACTED JWT]", text)
    return text


class Cluster:
    def __init__(self, kubeconfig: Path, context: str):
        self.kubeconfig = kubeconfig.resolve(strict=True)
        self.context = context

    def _read(self, arguments: list[str]) -> str:
        # Arguments originate only in the methods below; callers cannot submit commands.
        with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
            try:
                result = subprocess.run(
                    [
                        "kubectl",
                        "--kubeconfig",
                        str(self.kubeconfig),
                        "--context",
                        self.context,
                        "--request-timeout=10s",
                        *arguments,
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=errors,
                    timeout=15,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                raise ValueError("Cluster request unavailable or timed out") from error
            if result.returncode:
                # Raw kubectl errors can contain endpoints, authentication data or logs.
                raise ValueError("Cluster request failed; check access and resource selection")
            output.seek(0)
            data = output.read(1_048_577)
            if len(data) > 1_048_576:
                raise ValueError("Cluster response exceeded 1 MiB; narrow the selection")
            return data.decode("utf-8", errors="replace")

    def pods(self, namespace: str) -> list[dict]:
        # Reuse the strict resource-name boundary for GET requests too.
        SnapshotRequest(namespace=namespace, pod="placeholder", container="placeholder")
        data = json.loads(self._read(["get", "pods", "-n", namespace, "-o", "json"]))
        return [
            {
                "name": p["metadata"]["name"],
                "phase": p.get("status", {}).get("phase"),
                "containers": [c["name"] for c in p["spec"].get("containers", [])],
            }
            for p in data["items"]
        ]

    def snapshot(self, request: SnapshotRequest) -> dict:
        pod = json.loads(
            self._read(["get", "pod", request.pod, "-n", request.namespace, "-o", "json"])
        )
        spec = pod["spec"]
        if request.container not in {c["name"] for c in spec.get("containers", [])}:
            raise ValueError("Select a regular container belonging to this pod")
        uid = pod["metadata"]["uid"]
        status = next(
            (
                c
                for c in pod.get("status", {}).get("containerStatuses", [])
                if c["name"] == request.container
            ),
            {},
        )
        attempt = status.get("restartCount")
        collected = datetime.now(UTC).isoformat()
        observations = []
        warnings = [
            "Live showcase snapshot; unscored. Review text for sensitive information. "
            "Redaction is best effort. Healthy status does not establish a failure."
        ]

        def add(kind, text, **details):
            observations.append(
                Observation(
                    id=f"{kind}-{len(observations) + 1}",
                    kind=kind,
                    text=redact(text)[:16000],
                    details={
                        "namespace": request.namespace,
                        "pod": request.pod,
                        "container": request.container,
                        "attempt": attempt,
                        **details,
                    },
                )
            )

        add(
            "metadata",
            f"Live pod {request.namespace}/{request.pod}; selected container "
            f"{request.container}; current restart count {attempt}; captured {collected}. "
            "Snapshot is not atomic. Workload env and Secret/ConfigMap values are excluded.",
            pod_uid=uid,
            context=self.context,
            captured_at=collected,
        )
        add(
            "status",
            json.dumps(
                {
                    "phase": pod.get("status", {}).get("phase"),
                    "ready": status.get("ready"),
                    "state": status.get("state", {}),
                }
            ),
        )
        if status.get("lastState"):
            add(
                "termination",
                "Historical previous container state, not the current attempt: "
                + json.dumps(status["lastState"]),
                historical=True,
                attempt=attempt - 1 if attempt else None,
            )
        try:
            events = json.loads(
                self._read(
                    [
                        "get",
                        "events",
                        "-n",
                        request.namespace,
                        "--field-selector",
                        f"involvedObject.uid={uid}",
                        "-o",
                        "json",
                    ]
                )
            )["items"]
            for event in sorted(
                events, key=lambda e: e.get("lastTimestamp") or e.get("eventTime") or ""
            )[-30:]:
                add(
                    "event",
                    json.dumps(
                        {
                            key: event.get(key)
                            for key in (
                                "type",
                                "reason",
                                "message",
                                "count",
                                "firstTimestamp",
                                "lastTimestamp",
                            )
                        }
                    )[:4000],
                    scope="pod event; may refer to another container or an earlier attempt",
                    container=None,
                    attempt=None,
                    field_path=event.get("involvedObject", {}).get("fieldPath"),
                )
        except (ValueError, KeyError):
            warnings.append("Events unavailable; evidence is incomplete.")
        if request.include_logs:
            try:
                logs = self._read(
                    [
                        "logs",
                        request.pod,
                        "-n",
                        request.namespace,
                        "-c",
                        request.container,
                        "--tail=80",
                        "--limit-bytes=16000",
                        "--timestamps=true",
                    ]
                )
                add(
                    "log",
                    logs.strip() or "No log lines returned.",
                    scope="current container logs; last 80 lines / 16000 bytes; may be truncated",
                )
            except ValueError:
                warnings.append("Current logs unavailable; evidence is incomplete.")
        else:
            warnings.append("Logs were not requested.")
        # Detect replacement/restart during collection rather than assigning stale logs to a target.
        latest = json.loads(
            self._read(["get", "pod", request.pod, "-n", request.namespace, "-o", "json"])
        )
        current = next(
            (
                c
                for c in latest.get("status", {}).get("containerStatuses", [])
                if c["name"] == request.container
            ),
            {},
        )
        if (
            latest["metadata"]["uid"] != uid
            or current.get("restartCount") != attempt
            or current.get("containerID") != status.get("containerID")
            or current.get("state") != status.get("state")
        ):
            raise ValueError("Pod/container changed during capture; collect a fresh snapshot")
        return {
            "input": PromptInput(
                incident_id=f"live-{uuid4()}", observations=observations
            ).model_dump(),
            "warnings": warnings,
            "captured_at": collected,
        }
