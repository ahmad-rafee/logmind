import json

from logmind.cloudops_view import build_view, opaque_id

PODS = (
    "NAME READY STATUS RESTARTS AGE\n"
    "adservice-7b5ff9bbd7-r2s5r   0/1   ErrImagePull   0   30s\n"
    "frontend-6778bd7b8b-6rp94   1/1   Running   0   32s\n"
)
DESCRIBE = (
    "Name:             adservice-7b5ff9bbd7-r2s5r\n"
    "Annotations:      noisy=1\n"
    "Containers:\n  server:\n    State: Waiting\n      Reason: ImagePullBackOff\n"
    "Events:\n  Type  Reason  Age  From  Message\n  ----  ------  ---  ----  -------\n"
    "  Warning  Failed  14s  kubelet  Failed to pull image\n"
)


def make_case(tmp_path):
    raw = tmp_path / "raw_data"
    raw.mkdir()
    states = {
        "kubectl get pods -n boutique": PODS,
        "kubectl describe pods adservice-7b5ff9bbd7-r2s5r -n boutique": DESCRIBE,
        "kubectl get events -n boutique": "LAST SEEN TYPE REASON OBJECT MESSAGE\n5s Warning Failed pod/x boom\n",
    }
    (raw / "k8s_states.json").write_text(json.dumps(states))
    (raw / "alert.json").write_text("{}")
    cache = {
        'GetErrorLogs:{"namespace":"boutique","service_name":"adservice"}': {
            "total_errors": 2,
            "patterns": [{"count": 2, "sample": "pull failed"}],
        }
    }
    (tmp_path / "tool_cache.json").write_text(json.dumps(cache))
    return tmp_path


def test_view_is_label_free_and_chunked(tmp_path):
    case = make_case(
        tmp_path
    )  # no metadata.json or process-label exist: builder must not need them
    view = build_view(case, "boutique/startup/1")
    ids = [o.id for o in view.observations]
    assert view.incident_id == opaque_id("boutique/startup/1")
    assert "startup" not in view.incident_id and "boutique" not in view.incident_id
    assert len(ids) == len(set(ids))
    assert {"pod-1", "pod-2", "event-1", "log-adservice-1"} <= set(ids)
    assert "describe-1-event-1" in ids and "describe-1-containers" in ids
    assert not any("annotations" in i for i in ids)
    texts = {o.id: o.text for o in view.observations}
    assert "ImagePullBackOff" in texts["describe-1-containers"]
    assert texts["pod-1"] == "adservice-7b5ff9bbd7-r2s5r 0/1 ErrImagePull 0 30s"
