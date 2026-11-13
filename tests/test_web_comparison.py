"""Published data must remain pinned; editable ratings cannot replace original facts."""

import hashlib
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from logmind.evaluation import evaluate  # noqa: E402
from logmind.jsonl import read_incidents, read_jsonl  # noqa: E402
from logmind.review import EDITABLE_FIELDS, summarize_reviews  # noqa: E402
from logmind.schemas import PredictionRecord  # noqa: E402
from logmind.web.app import create_app  # noqa: E402
from logmind.web.comparison import ARCHIVE_SHA256, Archive, ReviewRatings  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def project(tmp_path):
    for relative in ("data/frozen/v1", "experiments/reports/phase0"):
        shutil.copytree(ROOT / relative, tmp_path / relative)
    return tmp_path


@pytest.fixture
def client(project):
    with TestClient(create_app(project), base_url="http://127.0.0.1") as client:
        yield client


def create(client, backend="model", seed="blank"):
    response = client.post("/api/reviews", json={"backend": backend, "seed": seed})
    assert response.status_code == 201, response.text
    return response.json()


def test_published_metrics_keep_full_denominator_and_review_separate(client, project):
    response = client.get("/api/comparison/phase0")
    assert response.status_code == 200
    result = response.json()
    assert result["integrity"]["archive_index_sha256"] == ARCHIVE_SHA256
    assert result["integrity"]["files"] == 217
    incidents = read_incidents(project / "data/frozen/v1/test.jsonl")
    for backend in ("rules", "model"):
        records = list(
            read_jsonl(
                project / f"experiments/reports/phase0/{backend}-test/records.jsonl",
                PredictionRecord,
            )
        )
        recomputed = evaluate(incidents, records)
        for key in (
            "n",
            "accuracy",
            "macro_f1_six_classes",
            "per_class",
            "confusion_matrix",
            "valid_outputs",
            "abstentions",
        ):
            assert result["metrics"][backend][key] == recomputed[key]
        assert result["metrics"][backend]["n"] == 50
        assert result["metrics"][backend]["reviewed_hallucination_rate"] is None
        assert result["reviews"][backend]["reviewer_types"] == ["agent"]
        assert result["reviews"][backend]["reviewed_predictions"] == 14
    assert result["reviews"]["model"]["unsupported_factual_claims"] == 9
    assert result["metrics"]["model"]["valid_outputs"] == 45
    benchmark = result["benchmark"]
    assert len(benchmark["incident_ids"]) == 7
    assert benchmark["repetitions"] == 3
    assert benchmark["backends"]["model"]["cold"]["n_measurements"] == 21
    assert benchmark["backends"]["model"]["warm"]["input_tokens"]["max"] == 1864
    assert "gpu" in result["hardware"]


def test_matching_pair_and_read_only_reports(client):
    cases = client.get("/api/comparison/incidents").json()["items"]
    assert len(cases) == 50
    assert all(row["split"] == "test" for row in cases)
    identifier = cases[0]["id"]
    pair = client.get(f"/api/comparison/incidents/{identifier}").json()
    assert pair["input"]["incident_id"] == identifier
    assert set(pair["input"]) == {"incident_id", "observations"}
    assert all(record["incident_id"] == identifier for record in pair["records"].values())
    assert "category" in pair["gold"]
    assert client.get("/api/comparison/incidents/unknown").status_code == 404
    response = client.get("/api/comparison/reports/model-metrics.json")
    assert response.status_code == 200
    assert response.json()["accuracy"] == 0.5
    assert "attachment" in response.headers["content-disposition"]
    assert client.get("/api/comparison/reports/worker.log").status_code == 404


@pytest.mark.parametrize("tamper", ["index", "artifact", "extra", "missing", "frozen", "symlink"])
def test_published_baseline_is_unavailable_when_any_integrity_check_fails(client, project, tamper):
    archive = project / "experiments/reports/phase0"
    if tamper == "index":
        with (archive / "SHA256SUMS").open("a") as stream:
            stream.write("\n")
    elif tamper == "artifact":
        (archive / "phase0-summary.json").write_text("{}")
    elif tamper == "extra":
        (archive / "extra.txt").write_text("untracked evidence")
    elif tamper == "missing":
        (archive / "hardware.json").unlink()
    elif tamper == "frozen":
        (project / "data/frozen/v1/test.jsonl").write_text("changed")
    else:
        (archive / "link").symlink_to(archive / "hardware.json")
    for path in (
        "/api/comparison/phase0",
        "/api/comparison/incidents",
        "/api/comparison/reports/model-metrics.json",
        "/api/reviews",
    ):
        response = client.get(path)
        assert response.status_code == 503
        assert "Published baseline unavailable" in response.json()["detail"]
    assert client.post("/api/reviews", json={"backend": "model"}).status_code == 503
    assert not (project / "experiments/runs/reviews").exists()


def test_blank_review_has_no_manufactured_completed_rate(client):
    draft = create(client)
    assert draft["completed_rows"] == 0
    assert draft["required_rows"] == len(draft["rows"]) == 14
    assert draft["reviewed_hallucination_rate"] is None
    assert draft["summary"] is None
    assert draft["validated_export"] is None
    assert draft["snapshots"] == []
    assert all(row["unsupported_factual_claim"] is None for row in draft["rows"])
    response = client.post(f"/api/reviews/{draft['id']}/validate", json={"revision": 0})
    assert response.status_code == 422
    assert client.get(f"/api/reviews/{draft['id']}").json()["snapshots"] == []


def test_only_rating_fields_are_editable_and_original_facts_cannot_be_submitted(client):
    assert set(ReviewRatings.model_fields) == EDITABLE_FIELDS
    draft = create(client)
    identifier = draft["rows"][0]["incident_id"]
    for field in (
        "observations",
        "prediction",
        "raw_response",
        "gold_category",
        "automatic_flags",
        "valid",
    ):
        response = client.patch(
            f"/api/reviews/{draft['id']}",
            json={
                "revision": 0,
                "updates": [{"incident_id": identifier, "ratings": {field: None}}],
            },
        )
        assert response.status_code == 422
    assert (
        client.patch(
            f"/api/reviews/{draft['id']}",
            json={
                "revision": 0,
                "updates": [{"incident_id": "outsider", "ratings": {"notes": "not allowed"}}],
            },
        ).status_code
        == 422
    )
    actual = client.get(f"/api/reviews/{draft['id']}").json()
    assert actual["rows"] == draft["rows"]
    assert actual["revision"] == 0


def test_complete_agent_copy_validates_with_existing_protocol_and_exports_new_artifacts(
    client, project
):
    draft = create(client, seed="published_agent")
    assert draft["completed_rows"] == 14
    assert draft["summary"] is None  # Completeness alone is not validation.
    response = client.post(f"/api/reviews/{draft['id']}/validate", json={"revision": 0})
    assert response.status_code == 200, response.text
    validated = response.json()
    assert validated["summary"]["unsupported_factual_claims"] == 9
    assert validated["summary"]["reviewer_types"] == ["agent"]
    assert all(row["reviewer"] == "Codex" for row in validated["rows"])
    export_id = validated["validated_export"]
    prefix = f"/api/reviews/{draft['id']}/exports/{export_id}/"
    for name in ("completed.jsonl", "sample.jsonl", "summary.json", "provenance.json"):
        result = client.get(prefix + name)
        assert result.status_code == 200
        assert "attachment" in result.headers["content-disposition"]
    directory = project / "experiments/runs/reviews" / draft["id"] / "exports" / export_id
    assert (
        summarize_reviews(directory / "sample.jsonl", directory / "completed.jsonl")
        == validated["summary"]
    )
    archived_sample = project / "experiments/reports/phase0/model-review-sample.jsonl"
    assert (directory / "sample.jsonl").read_bytes() == archived_sample.read_bytes()
    assert client.get(prefix + "provenance.json").json()["archive_index_sha256"] == ARCHIVE_SHA256
    assert client.get(prefix + "anything.txt").status_code == 404


def test_edit_invalidates_current_summary_but_retains_old_immutable_exports(client):
    draft = create(client, backend="rules", seed="published_agent")
    validated = client.post(f"/api/reviews/{draft['id']}/validate", json={"revision": 0}).json()
    old = f"/api/reviews/{draft['id']}/exports/{validated['validated_export']}/completed.jsonl"
    content = client.get(old).content
    patched = client.patch(
        f"/api/reviews/{draft['id']}",
        json={
            "revision": 0,
            "updates": [
                {
                    "incident_id": draft["rows"][0]["incident_id"],
                    "ratings": {
                        "notes": "Inspected evidence again; original agent attribution retained."
                    },
                }
            ],
        },
    ).json()
    assert patched["revision"] == 1
    assert patched["summary"] is None
    assert patched["reviewed_hallucination_rate"] is None
    assert client.get(old).content == content
    fresh = client.post(f"/api/reviews/{draft['id']}/validate", json={"revision": 1}).json()
    assert fresh["validated_export"] != validated["validated_export"]
    assert len(fresh["snapshots"]) == 2
    assert client.get(old).content == content


def test_revision_conflicts_prevent_lost_updates(client):
    draft = create(client)
    identifier = draft["rows"][0]["incident_id"]
    body = {
        "revision": 0,
        "updates": [{"incident_id": identifier, "ratings": {"reviewer": "Reviewer"}}],
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: client.patch(f"/api/reviews/{draft['id']}", json=body).status_code,
                range(2),
            )
        )
    assert sorted(results) == [200, 409]
    assert (
        client.post(f"/api/reviews/{draft['id']}/validate", json={"revision": 0}).status_code == 409
    )
    assert client.get(f"/api/reviews/{draft['id']}").json()["revision"] == 1


def test_inconsistent_ratings_do_not_produce_a_summary(client):
    draft = create(client, seed="published_agent")
    patch = {
        "revision": 0,
        "updates": [
            {
                "incident_id": draft["rows"][0]["incident_id"],
                "ratings": {"support_rating": "supported", "unsupported_factual_claim": True},
            }
        ],
    }
    assert client.patch(f"/api/reviews/{draft['id']}", json=patch).status_code == 200
    response = client.post(f"/api/reviews/{draft['id']}/validate", json={"revision": 1})
    assert response.status_code == 422
    assert "supported rating cannot include unsupported" in response.json()["detail"]


def test_export_checks_integrity_and_existing_archive_stays_unchanged(client, project):
    archive = Archive(project)
    before = {name: hashlib.sha256(value).hexdigest() for name, value in archive.snapshot().items()}
    draft = create(client, seed="published_agent")
    validated = client.post(f"/api/reviews/{draft['id']}/validate", json={"revision": 0}).json()
    path = (
        project
        / "experiments/runs/reviews"
        / draft["id"]
        / "exports"
        / validated["validated_export"]
        / "completed.jsonl"
    )
    path.write_text("changed")
    response = client.get(
        f"/api/reviews/{draft['id']}/exports/{validated['validated_export']}/completed.jsonl"
    )
    assert response.status_code == 422
    assert "checksum mismatch" in response.json()["detail"]
    after = {name: hashlib.sha256(value).hexdigest() for name, value in archive.snapshot().items()}
    assert before == after


def test_review_saves_survive_restart_and_mutations_require_local_origin(client, project):
    draft = create(client)
    assert (
        client.post(
            "/api/reviews", json={"backend": "rules"}, headers={"Origin": "https://other.example"}
        ).status_code
        == 403
    )
    assert (
        client.patch(f"/api/reviews/{draft['id']}", content=b"x" * (1024 * 1024 + 1)).status_code
        == 413
    )
    with TestClient(create_app(project), base_url="http://127.0.0.1") as restarted:
        assert restarted.get(f"/api/reviews/{draft['id']}").json() == draft
        assert restarted.get("/api/reviews").json()["items"][0]["id"] == draft["id"]
