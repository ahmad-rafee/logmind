"""Reproducible synthetic abstention supplement; never edits frozen v1 or runs models."""

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

from logmind.jsonl import read_incidents, write_jsonl
from logmind.schemas import Evidence, Incident, Observation, Prediction

VERSION = "abstention-v2-candidate"
SPLITS = ("train", "validation", "test")
NEGATIVE_FAMILIES = (
    "running_service",
    "completed_job",
    "recovered_attempt",
    "unrelated_container",
    "missing_diagnostics",
    "unspecified_target",
)
FAILURES = {
    "container_crash": [
        ("FATAL cannot open /srv/state/index: Permission denied; exiting 1", 1),
        ("startup: unrecognized option '--cache-policy=rapid'; exiting 2", 2),
        (
            (
                "loader: error while loading shared libraries: libcodec.so: cannot"
                " open shared object file"
            ),
            127,
        ),
    ],
    "oom_killed": [("OOMKilled", 137)] * 3,
    "image_pull_failure": [
        (
            "Failed to pull image registry.example.invalid/demo/api:v8: 403 Forbidden",
            "ErrImagePull",
        ),
        (
            "Failed to pull image registry.example.invalid/demo/api:v9: manifest unknown",
            "ImagePullBackOff",
        ),
        (
            (
                "Failed to pull image registry.example.invalid/demo/api:v10: x509:"
                " certificate has expired"
            ),
            "ErrImagePull",
        ),
    ],
    "probe_failure": [
        ("Readiness probe failed: HTTP probe failed with statuscode: 503", "readiness"),
        ("Startup probe failed: context deadline exceeded", "startup"),
        ("Liveness probe failed: dial tcp: connection refused", "liveness"),
    ],
    "missing_config": [
        ('ConfigMap "runtime-settings" not found', "configMap"),
        ('Secret "registry-reference" not found', "secret"),
        ('ConfigMap "worker-settings": couldn\'t find key "queue-name"', "configMap"),
    ],
    "scheduling_failure": [
        ("0/2 nodes are available: 2 Insufficient ephemeral-storage", "ephemeral-storage"),
        ("0/2 nodes are available: 2 node(s) had untolerated taint {workload: reserved}", "taint"),
        (
            (
                "0/2 nodes are available: 2 node(s) didn't have free ports for the"
                " requested pod ports"
            ),
            "host-port",
        ),
    ],
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


def baseline(split: str, family: str, seed: int) -> Incident:
    index = SPLITS.index(split)
    identity = sha(f"{VERSION}:{seed}:{split}:{family}".encode())
    namespace, pod, container = "demo-workloads", f"service-{identity[:7]}", "api"
    current = 1 if family == "recovered_attempt" else 0
    stamp = f"2026-11-{10 + index:02d}T09:15:00Z"
    started = f"2026-11-{10 + index:02d}T09:14:00Z"
    if family == "running_service" and index > 0:
        started = "2026-11-01T08:00:00Z" if index == 1 else "2026-10-20T08:00:00Z"
    details = {"namespace": namespace, "pod": pod, "container": container, "attempt": current}
    observations = []
    gold = []

    def add(kind, text, *, cite=False, **extra):
        identifier = f"{kind}-{sum(o.kind == kind for o in observations) + 1}"
        observation = Observation(
            id=identifier, kind=kind, text=text, details={**details, "captured_at": stamp, **extra}
        )
        observations.append(observation)
        if cite:
            gold.append(Evidence(observation_id=identifier, excerpt=text))

    def status(phase, ready, state, **extra):
        add(
            "status",
            json.dumps({"phase": phase, "ready": ready, "state": state}),
            cite=True,
            source="pod_status",
            phase=phase,
            ready=ready,
            state=state,
            **extra,
        )

    def event(text, reason, **extra):
        add(
            "event",
            text,
            cite=True,
            source="kubernetes_event",
            reason=reason,
            timestamp=stamp,
            **extra,
        )

    def running(ready=True):
        status("Running", ready, {"running": {"startedAt": started}}, restart_count=current)

    if family == "unspecified_target":
        add(
            "metadata",
            f"Pod {namespace}/{pod} has api and worker containers; no target was selected.",
            cite=True,
            source="pod_spec",
            container=None,
            attempt=None,
            containers=["api", "worker"],
        )
    else:
        add(
            "metadata",
            f"Selected container {container} in pod {namespace}/{pod}, attempt {current}.",
            source="pod_spec_and_target_selection",
            containers=["api", "worker"] if family == "unrelated_container" else ["api"],
            owner_kind="Job"
            if family in {"container_crash", "oom_killed", "completed_job"}
            else "Deployment",
            restart_policy="Never"
            if family in {"container_crash", "oom_killed", "completed_job"}
            else "Always",
        )
    checks = [
        (
            "Inspect the supplied target selection, current state, and "
            "time-aligned diagnostics without changing the workload."
        )
    ]
    if family in NEGATIVE_FAMILIES:
        category = "insufficient_evidence"
        if family == "running_service":
            running()
            message = [
                "INFO service ready; startup completed; error_count=0",
                "NOTICE nginx and php-fpm entered RUNNING state; ready to handle connections",
                "INFO diagnostic counters: fatal=0, exceptions=0; health HTTP 200",
            ][index]
            add("log", f"{started} {message}", cite=True, source="container_log")
            root = (
                "No failure is established for the selected container: it is "
                "Running and ready, and the supplied logs show normal operation. "
                "This is not proof of overall health."
            )
        elif family == "completed_job":
            status(
                "Succeeded",
                False,
                {
                    "terminated": {
                        "reason": "Completed",
                        "exitCode": 0,
                        "startedAt": started,
                        "finishedAt": stamp,
                    }
                },
                restart_count=0,
                owner_kind="Job",
                restart_policy="Never",
            )
            add(
                "log",
                f"{stamp} INFO task completed successfully; exit=0",
                cite=True,
                source="container_log",
            )
            root = (
                "The selected Job container completed successfully with exit code "
                "0. Its stopped process and ready=false do not establish a "
                "container failure."
            )
        elif family == "recovered_attempt":
            running()
            reason, code = ("OOMKilled", 137) if index == 0 else ("Error", index)
            add(
                "termination",
                f"Previous attempt 0 terminated: reason={reason}, exitCode={code}.",
                cite=True,
                source="historical_termination",
                historical=True,
                attempt=0,
                reason=reason,
                exit_code=code,
                finished_at=f"2026-11-{10 + index:02d}T09:13:58Z",
            )
            add(
                "log",
                f"{started} INFO startup complete; accepting requests",
                cite=True,
                source="container_log",
            )
            root = (
                "The selected current attempt is Running and ready. The prior "
                "attempt's termination does not establish a failure in this "
                "current attempt."
            )
        elif family == "unrelated_container":
            running()
            add(
                "termination",
                "worker attempt 0 terminated with reason OOMKilled and exitCode 137.",
                cite=True,
                source="pod_status",
                container="worker",
                attempt=0,
                reason="OOMKilled",
                exit_code=137,
            )
            root = (
                "No failure is established for the selected api container, which "
                "is Running and ready. The supplied OOM termination belongs to "
                "worker, not api."
            )
        elif family == "missing_diagnostics":
            status("Pending", None, {}, restart_count=0)
            root = (
                "Pending phase alone does not establish scheduling, image-pull, "
                "configuration, or another primary cause. Matching events and "
                "container state are absent."
            )
        else:
            add(
                "termination",
                "api attempt 0 terminated with OOMKilled and exitCode 137.",
                cite=True,
                source="pod_status",
                reason="OOMKilled",
                exit_code=137,
                attempt=0,
            )
            add(
                "event",
                "Readiness probe failed: HTTP statuscode: 503",
                cite=True,
                source="kubernetes_event",
                container="worker",
                attempt=0,
                reason="Unhealthy",
            )
            root = (
                "Different containers have different failure signals, and no "
                "target was selected. The supplied snapshot does not establish a "
                "single primary diagnosis."
            )
    else:
        category = family
        text, value = FAILURES[family][index]
        if family == "container_crash":
            status(
                "Failed",
                False,
                {
                    "terminated": {
                        "reason": "Error",
                        "exitCode": value,
                        "startedAt": started,
                        "finishedAt": stamp,
                    }
                },
                restart_count=0,
            )
            add("log", f"{stamp} {text}", cite=True, source="container_log")
            root = (
                f"The selected process terminated with exit code {value}; its "
                f"startup diagnostic reports: {text}. No deeper cause is "
                f"established."
            )
        elif family == "oom_killed":
            status(
                "Failed",
                False,
                {
                    "terminated": {
                        "reason": "OOMKilled",
                        "exitCode": 137,
                        "startedAt": started,
                        "finishedAt": stamp,
                    }
                },
                restart_count=0,
            )
            root = (
                "The selected current container attempt was terminated with reason"
                " OOMKilled. A memory leak, allocation spike, or deeper mechanism "
                "is not established."
            )
        elif family == "image_pull_failure":
            status("Pending", False, {"waiting": {"reason": value}}, restart_count=0)
            event(text, "Failed")
            root = (
                f"The selected container is waiting on image retrieval, and its "
                f"supplied pull event reports: {text}. No credential or registry "
                f"configuration cause is established."
            )
        elif family == "probe_failure":
            running(False)
            event(text, "Unhealthy", probe_type=value)
            root = (
                f"The selected container's {value} probe failed: {text}. The "
                f"underlying application or network cause is not established."
            )
        elif family == "missing_config":
            status(
                "Pending",
                False,
                {"waiting": {"reason": "CreateContainerConfigError"}},
                restart_count=0,
            )
            add(
                "metadata",
                (
                    f"The selected workload has a required {value} reference; "
                    f"optional=false. No values are supplied."
                ),
                source="pod_spec",
                optional=False,
            )
            event(text, "Failed")
            root = (
                f"A required workload configuration reference is unavailable: "
                f"{text}. No Secret values or deeper deletion history are supplied."
            )
        else:
            status("Pending", None, {}, pod_scheduled=False, node_name=None, restart_count=0)
            event(text, "FailedScheduling", constraint=value)
            root = (
                f"The selected pod is unscheduled and the scheduler reports: "
                f"{text}. No additional capacity or placement cause is established."
            )
    return Incident(
        id="case-" + identity[:24],
        scenario_id=f"a2-{split}-{family}",
        split=split,
        source="synthetic",
        category=category,
        root_cause=root,
        observations=observations,
        evidence=gold,
        expected_actions=checks,
        variant_tags=["baseline"],
    )


def variants(record: Incident, seed: int) -> list[Incident]:
    result = [record]
    for variant in ("reordered", "noisy"):
        value = record.model_copy(deep=True)
        key = sha(f"{seed}:{record.id}:{variant}".encode())
        value.id = "case-" + key[:24]
        value.variant_tags = [variant]
        rng = random.Random(key)
        if variant == "noisy":
            value.observations.append(
                Observation(
                    id="log-background",
                    kind="log",
                    text="INFO monitoring scrape completed; no diagnostic change reported.",
                    details={
                        "namespace": "demo-observability",
                        "pod": "metrics-agent",
                        "container": "collector",
                        "attempt": 0,
                        "source": "container_log",
                    },
                )
            )
        rng.shuffle(value.observations)
        # Revalidate reference excerpts and scope after perturbing presentation.
        result.append(Incident.model_validate(value.model_dump()))
    return result


def target(record: Incident) -> Prediction:
    if record.split != "train":
        raise ValueError("Supervised targets are restricted to train")
    prediction = Prediction(
        incident_id=record.id,
        category=record.category,
        root_cause=record.root_cause,
        evidence_ids=[e.observation_id for e in record.evidence],
        explanation=record.root_cause,
        recommended_checks=record.expected_actions,
        uncertain=record.category == "insufficient_evidence",
    )
    prediction.validate_against(record.to_prompt_input())
    return prediction


def prepare(project: Path, output: Path, seed: int = 42) -> dict:
    from logmind.freezing import verify_frozen
    from logmind.phase1_final import DATA_PIN

    if output.exists():
        raise ValueError("Output exists; choose a new candidate directory")
    if output.resolve().is_relative_to((project / "data/frozen").resolve()):
        raise ValueError("Candidate must not be written inside a frozen release")
    verify_frozen(project / "data/frozen/v1", DATA_PIN)
    families = (*FAILURES, *NEGATIVE_FAMILIES)
    baselines = [baseline(split, family, seed) for split in SPLITS for family in families]
    records = [v for row in baselines for v in variants(row, seed)]
    replay = [
        r
        for r in read_incidents(project / "data/frozen/v1/train.jsonl")
        if "baseline" in r.variant_tags
    ]
    if len(replay) != 14:
        raise ValueError("Expected the 14 original training baselines only")
    records = [*replay, *records]
    output.mkdir(parents=True)
    write_jsonl(output / "baselines.jsonl", baselines)
    write_jsonl(output / "incidents.jsonl", records)
    for split in SPLITS:
        write_jsonl(output / f"{split}.jsonl", [r for r in records if r.split == split])
    # Supervised targets are emitted for train only. Evaluation gold stays in Incident files.
    write_jsonl(output / "train-targets.jsonl", [target(r) for r in records if r.split == "train"])
    source = output / "reproduction"
    source.mkdir()
    for name in ("abstention_data.py", "schemas.py", "jsonl.py"):
        (source / name).write_bytes(Path(__file__).with_name(name).read_bytes())
    manifest = {
        "dataset_version": VERSION,
        "status": "candidate",
        "seed": seed,
        "source": "fictional_synthetic_plus_v1_train_baseline_replay",
        "frozen_v1_manifest_sha256": DATA_PIN,
        "replay_train_sha256": sha((project / "data/frozen/v1/train.jsonl").read_bytes()),
        "replay_ids": [r.id for r in replay],
        "new_scenarios": len(baselines),
        "records": len(records),
        "views_per_new_scenario": 3,
        "records_by_split": dict(Counter(r.split for r in records)),
        "categories_by_split": {
            split: dict(Counter(r.category for r in records if r.split == split))
            for split in SPLITS
        },
        "files": {
            str(p.relative_to(output)): sha(p.read_bytes())
            for p in sorted(output.rglob("*"))
            if p.is_file()
        },
    }
    save(output / "manifest.json", manifest)
    verify(output)
    return manifest


def verify(output: Path, expected_sha256: str | None = None) -> dict:
    content = (output / "manifest.json").read_bytes()
    if expected_sha256 is not None and sha(content) != expected_sha256:
        raise ValueError("Candidate manifest differs from expected pin")
    manifest = json.loads(content)
    if manifest["dataset_version"] != VERSION or manifest["records_by_split"] != {
        "train": 50,
        "validation": 36,
        "test": 36,
    }:
        raise ValueError("Unexpected candidate contract")
    actual = {
        str(p.relative_to(output))
        for p in output.rglob("*")
        if p.is_file() and p != output / "manifest.json"
    }
    if actual != set(manifest["files"]):
        raise ValueError("Candidate inventory differs")
    for name, checksum in manifest["files"].items():
        if sha((output / name).read_bytes()) != checksum:
            raise ValueError(f"Candidate checksum differs: {name}")
    records = read_incidents(output / "incidents.jsonl")
    if len(records) != 122 or manifest["records"] != len(records):
        raise ValueError("Candidate record count differs")
    if dict(Counter(r.split for r in records)) != manifest["records_by_split"]:
        raise ValueError("Candidate split counts differ")
    by_scenario = {}
    for record in records:
        by_scenario.setdefault(record.scenario_id, []).append(record)
    if len(by_scenario) != 50:
        raise ValueError("Candidate scenario count differs")
    baselines = read_incidents(output / "baselines.jsonl")
    if len(baselines) != 36 or baselines != [
        r for r in records if r.scenario_id.startswith("a2-") and r.variant_tags == ["baseline"]
    ]:
        raise ValueError("Candidate authored baselines differ")
    expected_new = {
        f"a2-{split}-{family}" for split in SPLITS for family in (*FAILURES, *NEGATIVE_FAMILIES)
    }
    if {k for k in by_scenario if k.startswith("a2-")} != expected_new:
        raise ValueError("Candidate scenario membership differs")
    for scenario in expected_new:
        rows = by_scenario[scenario]
        if len(rows) != 3 or {tuple(r.variant_tags) for r in rows} != {
            ("baseline",),
            ("reordered",),
            ("noisy",),
        }:
            raise ValueError("Candidate variant family differs")
    replay = [r for r in records if not r.scenario_id.startswith("a2-")]
    if [r.id for r in replay] != manifest["replay_ids"] or any(r.split != "train" for r in replay):
        raise ValueError("Replay is restricted to original train baselines")
    for split in SPLITS:
        counts = dict(Counter(r.category for r in records if r.split == split))
        if counts != manifest["categories_by_split"][split]:
            raise ValueError("Candidate category counts differ")
        if read_incidents(output / f"{split}.jsonl") != [r for r in records if r.split == split]:
            raise ValueError("Split membership/order differs")
    targets = [target(r).model_dump_json() for r in records if r.split == "train"]
    if (output / "train-targets.jsonl").read_text().splitlines() != targets:
        raise ValueError("Training supervision differs")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--expected-sha256")
    args = parser.parse_args()
    manifest = (
        verify(args.output, args.expected_sha256)
        if args.verify
        else prepare(Path.cwd(), args.output, args.seed)
    )
    print(
        json.dumps({"status": manifest["status"], "records_by_split": manifest["records_by_split"]})
    )


if __name__ == "__main__":
    main()
