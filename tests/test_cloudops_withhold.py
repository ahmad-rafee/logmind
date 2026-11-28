import importlib.util
import json
import sys
from pathlib import Path

import pytest

from logmind.cloudops_split import TEST_STRATA
from logmind.cloudops_withhold import (
    DECISIVE_CUES,
    DECISIVE_REASONS,
    EXCLUDED_BY_DESIGN,
    LEXICON_SIZE,
    decisive_event,
    eligible,
    event_count,
    matched_control,
    no_events_baseline_abstains,
    no_warning_baseline_abstains,
    priority_order,
    wanted_per_group,
    withhold,
)
from logmind.schemas import Observation, PromptInput

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def count(text: str) -> int:
    return len(text) // 4


def obs(i, kind, text, **details):
    return Observation(id=i, kind=kind, text=text, details=details)


def make_view(incident_id="cb-src"):
    tol = (
        "Tolerations: node.kubernetes.io/not-ready:NoExecute op=Exists for 300s "
        "node.kubernetes.io/unreachable:NoExecute op=Exists for 300s"
    )
    rows = [
        obs("pod-0", "metadata", "NAME READY STATUS RESTARTS AGE"),
        obs("pod-1", "status", "adservice-aaa-bbb 0/1 Pending 0 70s"),
        obs("pod-2", "status", "cartservice-aaa-bbb 1/1 Running 0 70s"),
        obs("deployments-0", "metadata", "NAME READY UP-TO-DATE AVAILABLE AGE"),
        obs("deployments-1", "status", "adservice 0/1 1 0 70s"),
        obs("deployments-2", "status", "cartservice 1/1 1 1 70s"),
        obs("deployments-3", "status", "emailservice 1/1 1 1 70s"),
        obs("replicasets-0", "metadata", "NAME DESIRED CURRENT READY AGE"),
        obs("replicasets-1", "status", "adservice-aaa 1 1 0 70s"),
        obs("replicasets-2", "status", "cartservice-aaa 1 1 1 70s"),
        obs("replicasets-3", "status", "emailservice-aaa 1 1 1 70s"),
        obs("services-0", "metadata", "NAME TYPE CLUSTER-IP EXTERNAL-IP PORT(S) AGE SELECTOR"),
        obs(
            "services-1", "status", "adservice ClusterIP 10.0.0.1 <none> 9555/TCP 70s app=adservice"
        ),
        obs(
            "services-2",
            "status",
            "cartservice ClusterIP 10.0.0.2 <none> 7070/TCP 70s app=cartservice",
        ),
        obs(
            "services-3",
            "status",
            "emailservice ClusterIP 10.0.0.3 <none> 5000/TCP 70s app=emailservice",
        ),
        obs("endpoints-0", "metadata", "NAME ENDPOINTS AGE"),
        obs("endpoints-1", "status", "adservice <none> 70s"),
        obs("endpoints-2", "status", "cartservice 10.1.1.1:7070 70s"),
        obs("endpoints-3", "status", "emailservice 10.1.1.2:5000,10.1.1.3:5000 + 1 more... 70s"),
        obs("nodes-0", "metadata", "NAME STATUS ROLES AGE VERSION"),
        obs("nodes-1", "status", "worker-01 Ready,SchedulingDisabled node 1d v1"),
        obs("resourcequota-0", "metadata", "NAME AGE REQUEST LIMIT"),
        obs("resourcequota-1", "status", "pod-quota 1m pods: 10/10"),
        obs(
            "event-1",
            "event",
            "119s Warning FailedScheduling pod/adservice-aaa-bbb 0/3 nodes: untolerated taint",
        ),
        obs(
            "event-2",
            "event",
            "119s Normal Started pod/cartservice-aaa-bbb Started container server",
        ),
        obs(
            "event-3",
            "event",
            "119s Normal Pulled pod/emailservice-aaa-bbb Container image already present",
        ),
        obs("alert-1", "metadata", json.dumps({"name": "adservice", "status": "ABNORMAL"})),
        obs("describe-1-name", "metadata", "Name: adservice-aaa-bbb"),
        obs("describe-1-namespace", "metadata", "Namespace: boutique"),
        obs("describe-1-node", "metadata", "Node: <none>"),
        obs("describe-1-status", "status", "Status: Pending"),
        obs("describe-1-conditions", "status", "Conditions: PodScheduled False"),
        obs("describe-1-labels", "metadata", "Labels: app=adservice pod-template-hash=aaa"),
        obs("describe-1-ip", "metadata", "IP:"),
        obs(
            "describe-1-containers",
            "status",
            "Containers: server: Image: adservice:v1 Limits: cpu 200m",
        ),
        obs("describe-1-node-selectors", "metadata", "Node-Selectors: <none>"),
        obs("describe-1-tolerations", "metadata", tol),
        obs(
            "describe-1-event-1",
            "event",
            "Warning FailedScheduling 70s default-scheduler 0/3 nodes untolerated",
        ),
        obs(
            "log-frontend-1",
            "log",
            "Failed to fetch the name of the cluster: GCE metadata not defined",
            service="frontend",
        ),
        obs("log-frontend-2", "log", "error: connection refused", service="frontend"),
    ]
    return PromptInput(incident_id=incident_id, observations=rows)


def by_id(view):
    return {o.id: o for o in view.observations}


def test_withhold_removes_exactly_the_decided_components_and_keeps_symptoms():
    view = make_view()
    w, removed = withhold(view)
    kept = by_id(w)
    assert {o.id for o in w.observations if o.kind == "event"} == {
        "event-2",
        "event-3",
    }  # routine rows stay
    assert not any(i.startswith("resourcequota") for i in kept)
    for gone in (
        "describe-1-labels",
        "describe-1-ip",
        "describe-1-containers",
        "describe-1-tolerations",
        "describe-1-node-selectors",
    ):
        assert gone not in kept
    for stay in (
        "describe-1-name",
        "describe-1-namespace",
        "describe-1-node",
        "describe-1-status",
        "describe-1-conditions",
        "pod-1",
        "pod-2",
        "alert-1",
        "log-frontend-2",
        "deployments-1",
        "replicasets-1",
    ):
        assert stay in kept and kept[stay].text == by_id(view)[stay].text
    assert kept["services-0"].text == "NAME TYPE CLUSTER-IP EXTERNAL-IP AGE"
    assert kept["services-1"].text == "adservice ClusterIP 10.0.0.1 <none> 70s"
    assert kept["nodes-0"].text == "NAME ROLES AGE VERSION"
    assert kept["nodes-1"].text == "worker-01 node 1d v1"
    assert [kept[f"endpoints-{i}"].text for i in (1, 2, 3)] == [
        "adservice <none> 70s",
        "cartservice <set> 70s",
        "emailservice <set> 70s",
    ]
    assert (
        removed["events"] == 2
        and removed["event-rows"] == 1
        and removed["describe-events"] == 1
        and removed["resourcequota"] == 2
        and w.incident_id != view.incident_id
    )


def test_withhold_is_label_free_and_stable_on_a_second_application():
    view = make_view()
    once, _ = withhold(view)
    twice, _ = withhold(once)
    assert [o.text for o in once.observations] == [o.text for o in twice.observations]
    assert withhold(view)[0].incident_id == withhold(view)[0].incident_id


def test_matched_control_keeps_decisive_text_and_hits_the_target_or_fails_the_fallback():
    view = make_view()
    ctrl = matched_control(view, 60, count)
    kept = by_id(ctrl.view)
    assert ctrl.ok and 0.8 * 60 <= ctrl.removed_tokens <= 1.2 * 60 + 15
    for decisive in (
        "event-1",
        "describe-1-event-1",
        "describe-1-containers",
        "pod-1",
        "alert-1",
        "services-1",
        "endpoints-1",
        "deployments-1",
        "replicasets-1",
        "log-frontend-2",
    ):
        assert decisive in kept
    assert "log-frontend-1" in ctrl.removed_ids  # GCE-metadata boilerplate goes first
    assert matched_control(view, 40, count).removed_ids == ["log-frontend-1"]
    assert ctrl.view.incident_id != view.incident_id
    huge = matched_control(view, 10_000, count)
    assert not huge.ok


def test_priority_order_round_robins_types_then_targets_with_one_case_per_source():
    cands = [
        {"rel": f"s/{t}/{x}/{i}", "root_cause": t, "fault_object": f"app/{x}"}
        for t in ("a", "b", "c")
        for x in ("p", "q")
        for i in range(2)
    ]
    order = priority_order(cands, "seed")
    assert len(order) == len({c["rel"] for c in order}) == len(cands)
    assert {c["root_cause"] for c in order[:3]} == {"a", "b", "c"}  # one per type first
    firsts = [(c["root_cause"], c["fault_object"]) for c in order[:6]]
    assert len(set(firsts)) == 6  # second pass moves to the other target
    assert order == priority_order(cands, "seed") and order != priority_order(cands, "other")


def test_counts_eligibility_and_baseline():
    assert [wanted_per_group(n) for n in (0, 1, 2, 3, 4, 5, 8, 22)] == [0, 0, 1, 1, 1, 2, 3, 7]
    assert not eligible("code_busy_loop", "Application_Code_Defect")
    assert not eligible("pod_cpu_overload", "Performance_Fault")
    assert not eligible("namespace_service_quota_exceeded", "Admission_Fault")
    assert eligible("taint_toleration_mismatch", "Scheduling_Fault")
    assert not eligible(
        "taint_toleration_mismatch",
        "Scheduling_Fault",
        extra_excluded=["taint_toleration_mismatch"],
    )
    assert len(EXCLUDED_BY_DESIGN) == 13
    view = make_view()
    w = withhold(view)[0]
    assert not no_events_baseline_abstains(view) and not no_events_baseline_abstains(
        w
    )  # events stay (A7)
    assert not no_warning_baseline_abstains(view) and no_warning_baseline_abstains(w)
    assert event_count(view) == 4 and event_count(w) == 2
    assert not eligible(
        "volume_mount_permission_denied", "Runtime_Fault", ["volume_mount_permission_denied"]
    )


def test_coverage_checker_treats_removed_components_as_absent_from_m2_on_only():
    cov = load_script("cloudops_view_coverage")
    view, (w, _) = make_view(), withhold(make_view())
    describe = {
        "tool_name": "DescribeResource",
        "arguments": {"resource_type": ["pods"], "name": "adservice-aaa-bbb"},
    }
    services = {"tool_name": "GetResources", "arguments": {"resource_type": ["services"]}}
    endpoints = {"tool_name": "GetResources", "arguments": {"resource_type": ["endpoints"]}}
    nodes = {"tool_name": "GetResources", "arguments": {"resource_type": ["nodes"]}}
    quota = {"tool_name": "GetResources", "arguments": {"resource_type": ["resourcequota"]}}
    events = {"tool_name": "GetResources", "arguments": {"resource_type": ["events"]}}
    deploys = {"tool_name": "GetResources", "arguments": {"resource_type": ["deployments"]}}
    for use in (describe, services, endpoints, nodes, quota, events):
        assert cov.covered(use, view, "M2")[0] and cov.covered(use, view, "M1")[0]
        assert not cov.covered(use, w, "M2")[0], use
    for use in (
        describe,
        services,
        endpoints,
        nodes,
    ):  # symptom-level milestones still see the components
        assert cov.covered(use, w, "M0")[0] and cov.covered(use, w, "M1")[0]
    assert (
        cov.covered(deploys, w, "M2")[0]
        and not cov.covered(deploys, w, "M2", decisive_only=True)[0]
    )
    assert cov.covered(deploys, w, "M1", decisive_only=True)[0]


def synthetic_cases():
    return [
        {
            "rel": f"s/c/{i}",
            "category": "Scheduling_Fault",
            "root_cause": rc,
            "fault_object": f"app/{i % 2}",
            "stratum": "train",
        }
        for i, rc in enumerate(["taint_toleration_mismatch", "node_selector_mismatch"] * 6)
    ] + [
        {
            "rel": f"s/x/{i}",
            "category": "Application_Code_Defect",
            "root_cause": "code_busy_loop",
            "fault_object": "app/f",
            "stratum": "train",
        }
        for i in range(6)
    ]


def test_build_sets_inherits_stratum_labels_controls_and_drops_invalid_pairs():
    builder = load_script("cloudops_build_abstention")
    cases = synthetic_cases()

    def view_for(c):
        return make_view(f"cb-{c['rel']}")

    def coverage_for(c, view):
        return {"M1": True, "M2": any(o.kind == "event" for o in view.observations)}

    records, summary = builder.build_sets(cases, count, 7, view_for, coverage_for)
    withheld = [r for r in records if r["kind"] == "withheld"]
    controls = [r for r in records if r["kind"] == "control"]
    assert (
        len(withheld) == len(controls) == 4 == summary["pairs_by_stratum"]["train"]
    )  # 12 eligible / 3
    assert {r["category"] for r in records} == {"Scheduling_Fault"}  # code_* excluded
    assert all(r["root_cause"] == "insufficient_evidence" and r["uncertain"] for r in withheld)
    assert all(r["root_cause"] == r["source_root_cause"] and not r["uncertain"] for r in controls)
    assert len({r["source_id"] for r in withheld}) == len(
        withheld
    )  # max one derived case per source
    assert all(r["stratum"] == "train" for r in records)
    assert {r["incident_id"] for r in records}.isdisjoint({r["source_id"] for r in records})

    def losing_coverage(c, view):  # the control loses M2 coverage its source has
        return {"M1": True, "M2": any(o.id == "log-frontend-1" for o in view.observations)}

    _, dropped = builder.build_sets(cases, count, 7, view_for, losing_coverage)
    assert dropped["dropped_coverage_invariant"] > 0 and dropped["pairs_by_stratum"] == {}

    def decisive_only_view(c):  # everything W removes is decisive, so no matched control can exist
        return PromptInput(
            incident_id=f"cb-{c['rel']}",
            observations=[
                obs("pod-0", "metadata", "NAME READY STATUS RESTARTS AGE"),
                obs("pod-1", "status", "adservice-aaa-bbb 0/1 Pending 0 70s"),
                obs(
                    "event-1",
                    "event",
                    "119s Warning FailedScheduling pod/adservice-aaa-bbb untolerated taint " * 4,
                ),
                obs("describe-1-containers", "status", "Containers: server: Limits: cpu 200m " * 8),
            ],
        )

    _, fallback = builder.build_sets(cases, count, 7, decisive_only_view, coverage_for)
    assert fallback["dropped_fallback"] > 0


def test_freeze_command_prints_counts_only_and_touches_only_test_strata(
    tmp_path, monkeypatch, capsys
):
    builder = load_script("cloudops_build_abstention")
    seen = {}

    class FakeTok:
        @staticmethod
        def from_pretrained(*a, **k):
            return type("T", (), {"encode": staticmethod(lambda text: [0] * count(text))})()

    monkeypatch.setattr("transformers.AutoTokenizer", FakeTok)
    monkeypatch.setattr(builder, "verify_pin", lambda repo: "pin")
    monkeypatch.setattr(
        builder.Assignment, "load", classmethod(lambda cls, p: type("A", (), {"revision": "r"})())
    )

    def fake_load(repo, assignment, strata):
        seen["strata"] = tuple(strata)
        return [dict(c, stratum="U-test", case_dir=tmp_path) for c in synthetic_cases()]

    monkeypatch.setattr(builder, "load_cases", fake_load)
    monkeypatch.setattr(builder, "build_view", lambda case_dir, rel: make_view(f"cb-{rel}"))
    monkeypatch.setattr(builder, "milestone_label", lambda repo, rel: {"milestones": []})
    monkeypatch.setattr(builder, "sha256", lambda p: "0" * 64)
    assignment_file = tmp_path / "a.json"
    assignment_file.write_text("{}")
    argv = [
        "x",
        "--repo",
        str(tmp_path),
        "--assignment",
        str(assignment_file),
        "--out",
        str(tmp_path / "out"),
        "--exclusions",
        str(tmp_path / "none.json"),
        "--freeze-test",
    ]
    monkeypatch.setattr(sys, "argv", argv)
    builder.main()
    printed = capsys.readouterr().out
    assert seen["strata"] == TEST_STRATA
    written = (tmp_path / "out" / "abstention_test_cases.jsonl").read_text().splitlines()
    assert written and {json.loads(line)["stratum"] for line in written} == {"U-test"}
    for line in written:  # no identifier, label or view text may reach stdout
        record = json.loads(line)
        for secret in (
            record["incident_id"],
            record["source_id"],
            record["source_root_cause"],
            "FailedScheduling",
        ):
            assert secret not in printed
    counts = json.loads(printed)
    assert counts["pairs_by_stratum"] == {"U-test": 4}
    assert (
        not (tmp_path / "out" / "manifest.json").exists()
        and (tmp_path / "out" / "manifest_test.json").exists()
    )


def test_dev_mode_never_loads_test_strata(tmp_path, monkeypatch):
    builder = load_script("cloudops_build_abstention")
    seen = {}

    class FakeTok:
        @staticmethod
        def from_pretrained(*a, **k):
            return type("T", (), {"encode": staticmethod(lambda text: [0] * count(text))})()

    monkeypatch.setattr("transformers.AutoTokenizer", FakeTok)
    monkeypatch.setattr(builder, "verify_pin", lambda repo: "pin")
    monkeypatch.setattr(
        builder.Assignment, "load", classmethod(lambda cls, p: type("A", (), {"revision": "r"})())
    )
    monkeypatch.setattr(
        builder, "load_cases", lambda repo, a, strata: seen.update(strata=tuple(strata)) or []
    )
    monkeypatch.setattr(builder, "sha256", lambda p: "0" * 64)
    f = tmp_path / "a.json"
    f.write_text("{}")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "x",
            "--repo",
            str(tmp_path),
            "--assignment",
            str(f),
            "--out",
            str(tmp_path / "o"),
            "--exclusions",
            str(tmp_path / "none.json"),
        ],
    )
    builder.main()
    assert seen["strata"] == ("train", "U-val", "S-val") and not set(seen["strata"]) & set(
        TEST_STRATA
    )


@pytest.mark.parametrize("stratum", TEST_STRATA)
def test_checks_script_refuses_test_strata(stratum, tmp_path, monkeypatch):
    checks = load_script("cloudops_abstention_checks")
    cases = tmp_path / "c.jsonl"
    cases.write_text(json.dumps({"stratum": stratum}) + "\n")
    monkeypatch.setattr(checks, "verify_pin", lambda repo: "pin")
    monkeypatch.setattr(checks.Assignment, "load", classmethod(lambda cls, p: object()))
    monkeypatch.setattr(sys, "argv", ["x", "--repo", str(tmp_path), "--cases", str(cases)])
    (tmp_path / "menu.json").write_text("{}")
    monkeypatch.setattr(checks.json, "loads", lambda b: {}) if False else None
    with pytest.raises(AssertionError):
        checks.main()


@pytest.mark.parametrize(
    ("row_id", "text", "expected"),
    [
        ("event-1", "119s Warning FailedScheduling pod/a 0/3 nodes: untolerated taint", True),
        ("event-2", "119s Normal Started pod/a Started container server", False),
        ("event-3", "119s Normal Pulled pod/a Container image x already present on machine", False),
        (
            "event-4",
            "119s Normal Scheduled pod/a Successfully assigned boutique/a to worker-01",
            False,
        ),
        ("event-5", "9s Normal SuccessfulCreate replicaset/a Created pod: a-1", False),
        (
            "event-6",
            "9s Normal ScalingReplicaSet deployment/a Scaled up replica set a-1 to 1",
            False,
        ),
        (
            "event-7",
            "4s Normal FailedBinding persistentvolumeclaim/p no persistent volumes available",
            True,
        ),
        (
            "event-8",
            "2m Normal Killing pod/a Container server failed liveness probe, will be restarted",
            True,
        ),
        ("event-9", "2m Normal BackOff pod/a Back-off pulling image x", True),
        (
            "describe-1-event-1",
            "Warning  FailedScheduling  109s  default-scheduler  0/4 nodes",
            True,
        ),
        (
            "describe-1-event-2",
            "Normal   Pulled     2m32s    kubelet    Container image already present",
            False,
        ),
        (
            "describe-1-event-3",
            "Normal   Created    2m32s    kubelet    Created container server",
            False,
        ),
        ("pod-1", "adservice-aaa 0/1 Pending 0 70s", False),  # not an event row
    ],
)
def test_decisive_event_lexicon(row_id, text, expected):
    kind = "event" if "event" in row_id else "status"
    assert decisive_event(obs(row_id, kind, text)) is expected


def test_lexicon_is_global_and_sized():
    assert LEXICON_SIZE == len(DECISIVE_REASONS) + len(DECISIVE_CUES) + 1 > 40


def test_control_removes_the_matched_event_count_from_routine_rows_only():
    view = make_view()
    w, removed = withhold(view)
    ctrl = matched_control(view, 80, count, removed)
    kept = by_id(ctrl.view)
    assert "event-1" in kept and "describe-1-event-1" in kept  # decisive rows are never removed
    # W removed one event-* and one describe-event row; the control removes one routine event-* row, no more
    removed_events = [i for i in ctrl.removed_ids if i.startswith("event-")]
    assert len(removed_events) == 1 and removed_events[0] in {"event-2", "event-3"}
    assert not [i for i in ctrl.removed_ids if i.startswith("describe-") and "event" in i]
    assert event_count(ctrl.view) == 3


def test_coverage_counts_only_decisive_events_from_m2_on():
    cov = load_script("cloudops_view_coverage")
    view, (w, _) = make_view(), withhold(make_view())
    events = {"tool_name": "GetResources", "arguments": {"resource_type": ["events"]}}
    assert cov.covered(events, w, "M1")[0]  # routine events still cover the symptom-level milestone
    assert not cov.covered(events, w, "M2")[0]
    assert cov.covered(events, view, "M2")[0]
    describe = {
        "tool_name": "DescribeResource",
        "arguments": {"resource_type": ["pods"], "name": "adservice-aaa-bbb"},
    }
    only_routine = PromptInput(
        incident_id="x",
        observations=[
            obs("describe-1-name", "metadata", "Name: adservice-aaa-bbb"),
            obs("describe-1-event-1", "event", "Normal   Pulled   2m   kubelet   image present"),
        ],
    )
    assert not cov.covered(describe, only_routine, "M2")[0]
    assert cov.covered(describe, only_routine, "M1")[0]


def test_relative_retention_and_event_validator():
    checks = load_script("cloudops_abstention_checks")
    view = make_view("cb-src")
    w, _ = withhold(view)
    label = {
        "milestones": [
            {
                "id": "M1",
                "admissible_tool_uses": [
                    {"tool_name": "GetResources", "arguments": {"resource_type": ["pods"]}}
                ],
            },
            {
                "id": "M2",
                "admissible_tool_uses": [
                    {
                        "tool_name": "GetResources",
                        "arguments": {"resource_type": ["events"]},
                        "evidence_patterns": [{"kind": "literal", "value": "untolerated taint"}],
                    }
                ],
            },
        ]
    }
    rec = {
        "kind": "withheld",
        "source_id": "cb-src",
        "category": "Scheduling_Fault",
        "source_root_cause": "taint_toleration_mismatch",
        "view_json": json.dumps(w.model_dump()),
    }
    labels = {"cb-src": label, "views": {"cb-src": view}}
    result = checks.check_coverage([rec], labels)
    assert result["m0_m1_relative_retention"] == 1.0 and result["m0_m1_relative_retention_pass"]
    assert result["strict_no_late_coverage"] == 1.0
    validator = checks.validate_events([rec], labels)
    assert validator["late_evidence_patterns_seen"] == 1
    assert validator["pattern_hits_in_remaining_events"] == 0  # the decisive row is gone
    leaky = dict(rec, view_json=json.dumps(view.model_dump()))
    assert checks.validate_events([leaky], labels)["pattern_hits_in_remaining_events"] >= 1


def test_trivial_baselines_and_stop_rule():
    checks = load_script("cloudops_abstention_checks")
    assert checks.best_threshold([1, 2, 2], [5, 6, 7])[:2] == (1.0, "<=")
    view = make_view("cb-src")
    w, _ = withhold(view)
    ctrl = matched_control(view, 80, count, {"event-rows": 1}).view
    records = [
        {"kind": "withheld", "source_id": "cb-src", "view_json": json.dumps(w.model_dump())},
        {"kind": "control", "source_id": "cb-src", "view_json": json.dumps(ctrl.model_dump())},
    ]
    out = checks.baselines(records, {"cb-src": view}, [view], count)
    assert out["no_events"]["prf_vs_controls"]["f1"] == 0.0  # events stay in the withheld view
    assert out["no_warning_events"]["withheld_recall"] == 1.0
    assert out["paired"]["n_pairs"] == 1 and out["paired"][
        "withheld_shorter_than_control_tokens"
    ] in (0.0, 1.0)
    assert out["stop_rule_tripped"] == (out["max_f1_vs_controls"] >= checks.STOP_F1)
    assert checks.STOP_F1 == 0.75 and checks.MIN_RETENTION == 0.95


def test_exclusion_file_lists_volume_mount_permission_denied():
    data = json.loads((ROOT / "data" / "cloudops" / "abstention_exclusions.json").read_bytes())
    assert "volume_mount_permission_denied" in data["types"]
