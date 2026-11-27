"""Evidence-withholding transform W, matched controls and source selection for abstention cases.

Design: DECISIONS.md A1-A6. W is one uniform, label-free transform of a view. Labels only decide which
source cases are eligible. Nothing here opens metadata.json or process-label/.
"""

import collections
import json
import random
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from logmind.cloudops_view import opaque_id
from logmind.schemas import Observation, PromptInput

ABSTENTION_TARGET = {"root_cause": "insufficient_evidence", "uncertain": True}

# A1: types whose decisive signal W would leave in place (alerts/logs) or whose symptom names the cause.
EXCLUDED_BY_DESIGN = frozenset(
    {
        "code_artificial_delay",
        "code_busy_loop",
        "code_excessive_file_reads",
        "code_excessive_file_writes",
        "code_memory_leak",
        "code_missing_parameter",
        "code_wrong_argument_order",
        "code_wrong_return",
        "pod_cpu_overload",
        "pod_network_delay",
        "node_network_delay",
        "node_network_packet_loss",
        "namespace_service_quota_exceeded",
    }
)
# A1: types added after failing A4 check 2 (filled in from data/cloudops/abstention_exclusions.json).
EXCLUDED_CATEGORIES = frozenset({"Application_Code_Defect", "Performance_Fault"})

KEEP_DESCRIBE = ("name", "namespace", "node", "status", "conditions")
DESCRIBE_ID = re.compile(r"^describe-(\d+)-(.+)$")
BOILERPLATE_SLUGS = ("ip", "ips", "start-time", "priority", "labels")
DEFAULT_TOLERATION = re.compile(r"node\.kubernetes\.io/(not-ready|unreachable):NoExecute")
HEALTHY_TABLES = ("services", "endpoints", "deployments", "replicasets")
CONTROL_LOW, CONTROL_HIGH = 0.8, 1.2

TokenCounter = Callable[[str], int]


def eligible(root_cause: str, category: str, extra_excluded=()) -> bool:
    return (
        root_cause not in EXCLUDED_BY_DESIGN
        and root_cause not in set(extra_excluded)
        and category not in EXCLUDED_CATEGORIES
    )


def view_tokens(view: PromptInput, count: TokenCounter) -> int:
    return count(json.dumps(view.model_dump(), ensure_ascii=False))


def _derived_id(source_id: str, kind: str) -> str:
    return opaque_id(f"{source_id}#{kind}")


def _table_header(view: PromptInput, prefix: str) -> list[str] | None:
    for o in view.observations:
        if o.id == f"{prefix}-0":
            return o.text.split()
    return None


def _strip_columns(obs: Observation, prefix: str, header: list[str]) -> Observation:
    tokens = obs.text.split()
    if (prefix == "services" and "PORT(S)" not in header) or (
        prefix == "nodes" and "STATUS" not in header
    ):
        return obs  # already stripped (W is idempotent)
    if prefix == "services":  # drop PORT(S) and SELECTOR
        port = header.index("PORT(S)")
        has_selector = "SELECTOR" in header
        if obs.id.endswith("-0"):
            keep = [t for t in tokens if t not in ("PORT(S)", "SELECTOR")]
        elif len(tokens) == len(header):
            drop = {port} | ({header.index("SELECTOR")} if has_selector else set())
            keep = [t for i, t in enumerate(tokens) if i not in drop]
        else:  # ragged row: drop the fixed port position and the trailing selector
            body = tokens[:-1] if has_selector else tokens
            keep = [t for i, t in enumerate(body) if i != port]
    elif prefix == "nodes":  # drop STATUS
        status = header.index("STATUS")
        keep = [t for i, t in enumerate(tokens) if i != status]
    else:  # endpoints: NAME ENDPOINTS AGE -> keep name, age; addresses become <none>/<set>
        if obs.id.endswith("-0") or len(tokens) < 3:
            return obs
        middle = " ".join(tokens[1:-1])
        keep = [tokens[0], "<none>" if middle == "<none>" else "<set>", tokens[-1]]
    return Observation(id=obs.id, kind=obs.kind, text=" ".join(keep), details=obs.details)


def withhold(view: PromptInput, incident_id: str | None = None) -> tuple[PromptInput, dict]:
    """Apply W. Returns the withheld view and a count of removed components."""
    headers = {p: _table_header(view, p) for p in ("services", "nodes", "endpoints")}
    removed: collections.Counter = collections.Counter()
    out = []
    for o in view.observations:
        prefix = o.id.split("-")[0]
        match = DESCRIBE_ID.match(o.id)
        if o.kind == "event":
            removed["events"] += 1
        elif prefix == "resourcequota":
            removed["resourcequota"] += 1
        elif match and match.group(2) not in KEEP_DESCRIBE:
            removed["describe-detail"] += 1
        elif prefix in headers and headers[prefix]:
            out.append(_strip_columns(o, prefix, headers[prefix]))
            removed[f"{prefix}-columns"] += 0 if o.id.endswith("-0") else 1
        else:
            out.append(o)
    new_id = incident_id or _derived_id(view.incident_id, "withheld")
    return PromptInput(incident_id=new_id, observations=out), dict(removed)


def _event_type(obs: Observation) -> str:
    tokens = obs.text.split()
    if obs.id.startswith("event-"):
        return tokens[1] if len(tokens) > 1 else ""
    return tokens[0] if tokens else ""


def _row_service(obs: Observation) -> str:
    name = obs.text.split()[0] if obs.text.split() else ""
    return name.rsplit("-", 1)[0] if obs.id.startswith("replicasets-") else name


def _protected_services(view: PromptInput) -> set[str]:
    """Services that carry decisive signal: abnormal pods, alerts, Warning events, empty endpoints, logs."""
    names = {
        o.text.split()[0]
        for o in view.observations
        if o.id.startswith("services-") and o.id != "services-0" and o.text.split()
    }
    blob = []
    for o in view.observations:
        if o.id.startswith("alert-") or (o.kind == "event" and " Warning " in f" {o.text} "):
            blob.append(o.text)
        elif o.id.startswith("pod-") and o.id != "pod-0":
            f = o.text.split()
            ready = f[1].partition("/") if len(f) > 2 else ("", "", "")
            if len(f) > 3 and (f[2] != "Running" or ready[0] != ready[2] or f[3] != "0"):
                blob.append(o.text)
        elif o.kind == "log":
            blob.append(str(o.details.get("service", "")))
    text = "\n".join(blob)
    protected = {n for n in names if n in text}
    for o in view.observations:  # services without endpoints are a symptom (M1), never removable
        if (
            o.id.startswith("endpoints-")
            and o.id != "endpoints-0"
            and o.text.split()[1:2] == ["<none>"]
        ):
            protected.add(o.text.split()[0])
    return protected


def control_candidates(view: PromptInput) -> list[Observation]:
    """Non-decisive observations in removal priority order (DECISIONS A2)."""
    protected = _protected_services(view)
    obs = view.observations
    pools: list[list[Observation]] = [[], [], [], []]
    for o in obs:
        match = DESCRIBE_ID.match(o.id)
        slug = match.group(2) if match else ""
        prefix = o.id.split("-")[0]
        if o.kind == "log" and "GCE metadata" in o.text:
            pools[0].append(o)
        elif o.kind == "event" and _event_type(o) == "Normal":
            pools[1].append(o)
        elif match and (
            slug in BOILERPLATE_SLUGS
            or (slug == "node-selectors" and o.text.rstrip().endswith("<none>"))
            or (slug == "tolerations" and _only_default_tolerations(o.text))
        ):
            pools[2].append(o)
        elif (
            prefix in HEALTHY_TABLES
            and not o.id.endswith("-0")
            and _row_service(o) not in protected
        ):
            pools[3].append(o)
    return [o for pool in pools for o in pool]


def _only_default_tolerations(text: str) -> bool:
    entries = [ln for ln in re.split(r"\s{2,}|\n", text) if "NoExecute" in ln or "NoSchedule" in ln]
    return (
        bool(entries)
        and all(DEFAULT_TOLERATION.search(e) for e in entries)
        and "NoSchedule" not in text
    )


@dataclass
class Control:
    view: PromptInput
    removed_tokens: int
    target_tokens: int
    ok: bool
    removed_ids: list[str] = field(default_factory=list)


def matched_control(view: PromptInput, target_tokens: int, count: TokenCounter) -> Control:
    """Remove about `target_tokens` of non-decisive text, greedily in candidate order (never overshooting 120%)."""
    chosen, spent = [], 0
    for o in control_candidates(view):
        if spent >= target_tokens:
            break
        cost = count(json.dumps(o.model_dump(), ensure_ascii=False))
        if spent + cost <= CONTROL_HIGH * target_tokens:
            chosen.append(o.id)
            spent += cost
    drop = set(chosen)
    kept = [o for o in view.observations if o.id not in drop]
    control = PromptInput(incident_id=_derived_id(view.incident_id, "control"), observations=kept)
    actual = view_tokens(view, count) - view_tokens(control, count)
    return Control(
        control, actual, target_tokens, actual >= CONTROL_LOW * target_tokens, sorted(drop)
    )


def priority_order(candidates: list[dict], seed: int | str) -> list[dict]:
    """Seeded round-robin over root-cause types, then fault targets, within each type (max one per source)."""
    rng = random.Random(seed)
    by_type: dict[str, dict[str, list[dict]]] = {}
    for c in sorted(candidates, key=lambda c: c["rel"]):
        by_type.setdefault(c["root_cause"], {}).setdefault(c["fault_object"], []).append(c)
    type_order = sorted(by_type)
    rng.shuffle(type_order)
    targets = {t: sorted(by_type[t]) for t in type_order}
    for t in type_order:
        rng.shuffle(targets[t])
        for x in targets[t]:
            rng.shuffle(by_type[t][x])
    cursor = dict.fromkeys(type_order, 0)
    out: list[dict] = []
    while any(by_type[t][x] for t in type_order for x in targets[t]):
        for t in type_order:
            for _ in range(len(targets[t])):
                x = targets[t][cursor[t] % len(targets[t])]
                cursor[t] += 1
                if by_type[t][x]:
                    out.append(by_type[t][x].pop())
                    break
    return out


def wanted_per_group(n_eligible: int) -> int:
    """About one abstention case per three eligible sources."""
    return int(n_eligible / 3 + 0.5)


def no_events_baseline_abstains(view: PromptInput) -> bool:
    """Format-shortcut baseline (A5): abstain iff the view has no event observation."""
    return not any(o.kind == "event" for o in view.observations)
