"""Build a bounded, namespace-wide, label-free PromptInput from a Cloud-OpsBench Boutique snapshot.

Draft view v2 (see experiments/METHODOLOGY_V2_PROTOCOL.md). Reads only raw_data/ files and the
cached tool outputs; it never opens metadata.json or process-label/, and case IDs are opaque
hashes, because directory names carry the fault category.
"""

import hashlib
import json
import re
from pathlib import Path

from logmind.schemas import Observation, PromptInput

MAX_DESCRIBE = 5
MAX_LOG_SERVICES = 5
MAX_EVENTS = 50
SKIP_SECTIONS = {"Annotations", "QoS Class", "Controlled By"}
SECTION = re.compile(r"^([A-Z][A-Za-z\- ]*):(.*)$")
UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def opaque_id(relative_path: str) -> str:
    return "cb-" + hashlib.sha256(relative_path.encode()).hexdigest()[:10]


def _seconds(text: str) -> int:
    return sum(int(n) * UNITS[u] for n, u in re.findall(r"(\d+)([smhd])", text))


def _pods(states: dict, namespace: str):
    text = states.get(f"kubectl get pods -n {namespace}", "")
    rows = []
    for line in text.splitlines()[1:]:
        f = line.split()
        if len(f) >= 5:
            rows.append(
                {
                    "line": line,
                    "name": f[0],
                    "ready": f[1],
                    "status": f[2],
                    "restarts": f[3],
                    "age": f[-1],
                }
            )
    return rows


def _abnormal(row) -> int:
    a, _, b = row["ready"].partition("/")
    return 3 * (row["status"] != "Running" or a != b) + 2 * (
        row["restarts"].isdigit() and int(row["restarts"]) > 0
    )


TABLES = (  # (observation prefix, cached command suffix)
    ("deployments", "get deployments -n {ns}"),
    ("replicasets", "get replicasets -n {ns}"),
    ("services", "get services -n {ns} -o wide"),
    ("endpoints", "get endpoints -n {ns}"),
    ("nodes", "get nodes -n {ns}"),
    ("resourcequota", "get resourcequota -n {ns}"),
)


def _event_text(states: dict, namespace: str) -> str:
    # Prefer the bounded, recency-sorted variants the snapshot already cached.
    for tail in ("tail -n 20", "tail -n 50"):
        key = f"kubectl get events -n {namespace} --sort-by='.lastTimestamp' | {tail}"
        if states.get(key):
            return states[key]
    return states.get(f"kubectl get events -n {namespace}", "")


def _describe_observations(prefix: str, text: str):
    sections, current = [], None
    for line in text.splitlines():
        match = SECTION.match(line) if line and not line[0].isspace() else None
        if match:
            current = [match.group(1), [line]]
            sections.append(current)
        elif current is not None:
            current[1].append(line)
    out = []
    for name, lines in sections:
        if name in SKIP_SECTIONS:
            continue
        slug = re.sub(r"[^a-z]+", "-", name.lower()).strip("-")
        if name == "Events":
            rows = [
                ln.strip()
                for ln in lines[1:]
                if ln.strip() and not ln.strip().startswith(("Type ", "----"))
            ]
            out += [
                Observation(id=f"{prefix}-event-{i}", kind="event", text=row)
                for i, row in enumerate(rows, 1)
            ]
        else:
            kind = (
                "status"
                if name in {"Status", "Containers", "Conditions", "Init Containers"}
                else "metadata"
            )
            out.append(Observation(id=f"{prefix}-{slug}", kind=kind, text="\n".join(lines).strip()))
    return out


def build_view(case_dir: Path, relative_path: str) -> PromptInput:
    raw = case_dir / "raw_data"
    states = json.loads((raw / "k8s_states.json").read_bytes())
    namespace = next(k for k in states if k.startswith("kubectl get pods -n ")).split()[4]
    pods = _pods(states, namespace)
    header = states.get(f"kubectl get pods -n {namespace}", "").splitlines()[:1]
    obs = (
        [Observation(id="pod-0", kind="metadata", text=" ".join(header[0].split()))]
        if header
        else []
    )
    obs += [
        Observation(id=f"pod-{i}", kind="status", text=" ".join(p["line"].split()))
        for i, p in enumerate(pods, 1)
    ]

    for prefix, command in TABLES:
        lines = [
            ln
            for ln in states.get("kubectl " + command.format(ns=namespace), "").splitlines()
            if ln.strip()
        ]
        if lines:
            obs.append(
                Observation(id=f"{prefix}-0", kind="metadata", text=" ".join(lines[0].split()))
            )
        for i, line in enumerate(lines[1:], 1):
            obs.append(Observation(id=f"{prefix}-{i}", kind="status", text=" ".join(line.split())))

    event_lines = [ln for ln in _event_text(states, namespace).splitlines()[1:] if ln.strip()]
    if len(event_lines) > MAX_EVENTS:  # unsorted full dump: keep the most recent rows
        event_lines = sorted(event_lines, key=lambda ln: _seconds(ln.split()[0]))[:MAX_EVENTS]
    for i, line in enumerate(event_lines, 1):
        obs.append(Observation(id=f"event-{i}", kind="event", text=" ".join(line.split())))

    alerts = json.loads((raw / "alert.json").read_bytes())
    for i, alert in enumerate(alerts.get("alerts", []) if isinstance(alerts, dict) else [], 1):
        obs.append(Observation(id=f"alert-{i}", kind="metadata", text=json.dumps(alert, indent=1)))

    ranked = sorted((p for p in pods if _abnormal(p)), key=lambda p: (-_abnormal(p), p["name"]))
    for i, pod in enumerate(ranked[:MAX_DESCRIBE], 1):
        text = states.get(f"kubectl describe pods {pod['name']} -n {namespace}", "")
        obs += _describe_observations(f"describe-{i}", text)

    cache = json.loads((case_dir / "tool_cache.json").read_bytes())
    logs = []
    for key, value in cache.items():
        if key.startswith("GetErrorLogs:") and value:
            data = value if isinstance(value, dict) else json.loads(value)
            logs.append(
                (
                    -data.get("total_errors", 0),
                    json.loads(key.split(":", 1)[1])["service_name"],
                    data,
                )
            )
    for _, service, data in sorted(logs, key=lambda x: (x[0], x[1]))[:MAX_LOG_SERVICES]:
        for n, pattern in enumerate(data.get("patterns", []), 1):
            obs.append(
                Observation(
                    id=f"log-{service}-{n}",
                    kind="log",
                    text=pattern.get("sample", ""),
                    details={"service": service, "count": pattern.get("count", 0)},
                )
            )
    return PromptInput(incident_id=opaque_id(relative_path), observations=obs)
