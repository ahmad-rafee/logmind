"""Repeatable browser acceptance in disposable workspaces; never tune held-out models.

Run through make web-browser-check. Playwright/browser dependencies are optional.
Only --model loads GPU weights, on one development incident with the existing config.
"""

import argparse
import hashlib
import importlib.metadata
import json
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from logmind.jsonl import read_incidents
from logmind.review import summarize_reviews
from logmind.schemas import PredictionRecord, PromptInput
from logmind.web.comparison import ARCHIVE_SHA256, Archive
from logmind.web.service import PHASE0_DATASET_SHA256


def digest(content):
    return hashlib.sha256(content).hexdigest()


def inventory(project):
    # Verification checks both published pins, all sealed bytes, and extra files.
    data = Archive(project).snapshot()
    return {name: digest(content) for name, content in data.items()}


@contextmanager
def server(project, log):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with log.open("wb") as stream:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "logmind.web.server",
                "--project",
                str(project),
                "--port",
                str(port),
            ],
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=stream,
        )
        base = f"http://127.0.0.1:{port}"
        try:
            deadline = monotonic() + 15
            while monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"Server exited: see {log}")
                try:
                    with urlopen(base + "/api/status", timeout=1) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError):
                    sleep(0.1)
            else:
                raise TimeoutError(f"Server startup timed out: see {log}")
            yield base
        finally:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


class Acceptance:
    def __init__(self, project, output, model, browser_path):
        self.project, self.output, self.model, self.browser_path = (
            project,
            output,
            model,
            browser_path,
        )
        self.report = {"status": "running", "mode": "model" if model else "cpu", "checks": []}
        self.errors = []
        self.submissions = []

    def passed(self, name, **details):
        self.report["checks"].append({"name": name, "status": "passed", "details": details})
        print(f"PASS {name}", flush=True)

    def screenshot(self, page, name, selector=None):
        target = page.locator(selector) if selector else page
        target.screenshot(path=str(self.output / name))

    def download(self, page, link, name):
        with page.expect_download() as event:
            link.click()
        path = self.output / name
        event.value.save_as(path)
        return path

    def watch(self, page):
        page.on("pageerror", lambda error: self.errors.append(str(error)))

        def request_seen(request):
            if request.method == "POST" and request.url.endswith("/api/diagnosis/jobs"):
                body = json.loads(request.post_data)
                assert set(body) == {"backend", "inputs"}
                assert all(set(item) == {"incident_id", "observations"} for item in body["inputs"])
                self.submissions.append(body)

        page.on("request", request_seen)

    @staticmethod
    def selected_case(page):
        page.locator("#incident-source").select_option("frozen")
        page.locator("#incident-split").select_option("validation")
        expect(page.locator("#browser-notice")).to_contain_text("Frozen validation")
        page.locator("#incident-scenario").select_option("config-03")
        page.locator("#incident-variant").select_option("baseline")
        expect(page.locator("#result-count")).to_have_text("1 / 50 CASES")
        page.locator(".incident-card").click()
        expect(page.locator("#diagnosis-run")).to_be_enabled()

    def browse(self, page, workspace):
        page.goto(self.base, wait_until="networkidle")
        expect(page.locator("#incident-count")).to_have_text("150")
        page.keyboard.press("Tab")
        expect(page.locator(".skip-link")).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.locator("#main")).to_be_focused()
        self.screenshot(page, "overview.png")
        page.locator("#incidents-nav").focus()
        page.keyboard.press("Enter")
        expect(page.locator("#result-count")).to_have_text("50 / 50 CASES")
        expect(page.locator("#incident-split")).to_have_value("validation")
        self.selected_case(page)
        assert page.locator(".observation-group").count() == 5
        assert set(json.loads(page.locator("#raw-input-text").text_content())) == {
            "incident_id",
            "observations",
        }
        page.locator("#gold-view > summary").click()
        expect(page.locator("#gold-content")).to_contain_text("missing_config")
        page.locator("#incident-split").select_option("test")
        expect(page.locator("#test-notice")).to_be_visible()
        page.locator("#incident-split").select_option("validation")
        self.selected_case(page)
        self.passed("overview_keyboard_development_defaults_gold_separation")

        page.locator("#diagnosis-backend").select_option("rules")
        page.locator("#diagnosis-run").click()
        expect(page.locator("#diagnosis-outcome")).to_contain_text(
            "Minimum category evidence present", timeout=15000
        )
        page.locator(".evidence-citations a").first.click()
        expect(page.locator(".cited-observation")).to_be_focused()
        path = self.download(
            page,
            page.get_by_role("link", name="Authoritative records.jsonl", exact=True),
            "rules-records.jsonl",
        )
        record = PredictionRecord.model_validate_json(path.read_bytes())
        visible = PromptInput.model_validate_json(page.locator("#raw-input-text").text_content())
        record.prediction.validate_against(visible)
        self.passed(
            "rules_prediction_citations_authoritative_download", backend=record.run.backend_id
        )

        labeled = read_incidents(workspace / "data/frozen/v1/validation.jsonl")[0]
        supplied = self.output / "supplied.jsonl"
        supplied.write_text(labeled.model_dump_json() + "\n")
        page.locator("#import-panel > summary").click()
        page.locator("#import-file").set_input_files(supplied)
        page.locator("#validate-file").click()
        expect(page.locator("#result-count")).to_have_text("1 CASES")
        page.locator(".incident-card").click()
        expect(page.locator("#selected-id")).to_have_text(labeled.id)
        page.locator("#diagnosis-run").click()
        expect(page.locator("#diagnosis-outcome")).to_contain_text(
            "Minimum category evidence present", timeout=15000
        )
        page.locator(".evidence-citations a").first.click()
        expect(page.locator(".cited-observation")).to_be_focused()
        path = self.download(
            page,
            page.get_by_role("link", name="Authoritative records.jsonl", exact=True),
            "supplied-rules-records.jsonl",
        )
        supplied_record = PredictionRecord.model_validate_json(path.read_bytes())
        supplied_record.prediction.validate_against(labeled.to_prompt_input())
        self.passed("supplied_incident_prediction_exact_evidence_export")
        page.locator("#import-text").fill(labeled.model_dump_json() + '\n{"broken":true}\n')
        page.locator("#validate-paste").click()
        expect(page.locator("#import-errors")).to_contain_text("import:2:")
        expect(page.locator("#result-count")).to_have_text("1 CASES")
        page.locator("#import-contract").select_option("input")
        text = "<img src=x onerror=alert(1)>\n" + "x" * 4000
        body = {
            "incident_id": "acceptance-unknown",
            "observations": [
                {
                    "id": "<script>literal</script>",
                    "kind": "log",
                    "text": text,
                    "details": {"container": "api", "attempt": 0},
                }
            ],
        }
        page.locator("#import-text").fill(json.dumps(body))
        page.locator("#validate-paste").click()
        expect(page.locator(".incident-card strong")).to_have_text("acceptance-unknown")
        page.locator(".incident-card").click()
        expect(page.locator("#no-gold")).to_be_visible()
        assert page.locator(".observation-text").text_content() == text
        assert page.locator("#incident-detail img, #incident-detail script").count() == 0
        page.locator("#diagnosis-run").click()
        expect(page.locator("#diagnosis-outcome")).to_contain_text("Abstention", timeout=15000)
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        self.screenshot(page, "narrow-evidence.png", "#incidents-view")
        page.set_viewport_size({"width": 1440, "height": 1080})
        self.passed("file_paste_errors_escaped_long_logs_unlabeled_abstention_narrow_layout")

    def comparison_and_review(self, page):
        submitted_before = len(self.submissions)
        page.locator("#comparison-nav").click()
        expect(page.locator("#comparison-notice")).to_contain_text("217 archive files")
        expect(page.locator("#quality-table")).to_contain_text("25/50 (50.0%)")
        expect(page.locator("#quality-table")).to_contain_text("9/14 (64.3%)")
        expect(page.locator("#benchmark-table")).to_contain_text("model · cold")
        expect(page.locator("#benchmark-table")).to_contain_text("model · warm")
        page.locator("#comparison-case").select_option(index=1)
        expect(page.locator("#comparison-pair .prediction-card")).to_have_count(2)
        page.locator("#comparison-pair .evidence-citations a").first.click()
        expect(page.locator("#comparison-evidence .cited-observation")).to_be_focused()
        self.screenshot(page, "comparison.png", "#quality-table")
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("#comparison-matrices").evaluate("el => el.parentElement.open = true")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator("#comparison-matrices").evaluate("el => el.parentElement.open = false")
        page.set_viewport_size({"width": 1440, "height": 1080})
        self.passed("full_n_comparison_shared_citations_cold_warm_narrow_matrices")

        page.locator("#review-nav").click()
        expect(page.locator("#review-notice")).to_contain_text("Baseline integrity verified")
        page.locator("#review-backend").select_option("model")
        page.locator("#review-create").click()
        expect(page.locator("#review-progress")).to_contain_text("0/14 complete rows")
        expect(page.locator("#review-summary")).to_contain_text("No validated reviewed rate")
        page.locator("#review-validate").click()
        expect(page.locator("#review-notice")).to_contain_text(
            "validation errors for CompletedReview"
        )
        page.locator("#rating-notes").fill("Partial acceptance-test draft; not a factual review.")
        expect(page.locator("#review-case")).to_be_disabled()
        expect(page.locator("#review-validate")).to_be_disabled()
        page.locator("#review-save").click()
        expect(page.locator("#review-notice")).to_contain_text("Ratings saved")
        expect(page.locator("#review-summary")).to_contain_text("No validated reviewed rate")
        page.locator("#review-seed").select_option("published_agent")
        page.locator("#review-create").click()
        expect(page.locator("#review-notice")).to_contain_text("Copied published agent ratings")
        expect(page.locator("#rating-reviewer")).to_have_value("Codex")
        expect(page.locator("#rating-type")).to_have_value("agent")
        page.locator("#review-validate").click()
        expect(page.locator("#review-summary")).to_contain_text("9/14 (64.3%)")
        identifier = page.locator("#review-history").input_value()
        for name in ("completed.jsonl", "sample.jsonl", "summary.json", "provenance.json"):
            self.download(
                page,
                page.locator("#review-exports").get_by_role("link", name=name, exact=True),
                "review-" + name,
            )
        actual = summarize_reviews(
            self.output / "review-sample.jsonl", self.output / "review-completed.jsonl"
        )
        assert actual == json.loads((self.output / "review-summary.json").read_text())
        assert actual["reviewer_types"] == ["agent"]
        self.screenshot(page, "review.png", "#review-editor")
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.reload(wait_until="networkidle")
        page.locator("#review-history").select_option(identifier)
        expect(page.locator("#review-summary")).to_contain_text("9/14 (64.3%)")
        page.set_viewport_size({"width": 1440, "height": 1080})
        assert len(self.submissions) == submitted_before
        self.review_id = identifier
        self.passed(
            "null_partial_review_rates_agent_attribution_full_validation_exports_reload",
            unsupported=9,
            reviewed=14,
        )

    def model_run(self, page):
        page.locator("#incidents-nav").click()
        self.selected_case(page)
        page.locator("#diagnosis-backend").select_option("model")
        expect(page.locator("#model-availability")).to_contain_text("ready_to_load")
        page.locator("#diagnosis-run").click()
        expect(page.locator("#diagnosis-cancel")).to_be_visible()
        expect(page.locator("#diagnosis-run")).to_be_disabled()
        page.locator("#diagnosis-cancel").click()
        expect(page.locator("#diagnosis-status")).to_contain_text("cancelled", timeout=15000)
        expect(page.locator("#diagnosis-run")).to_be_enabled()
        page.locator("#diagnosis-run").click()
        phases, deadline = set(), monotonic() + 180
        while monotonic() < deadline:
            text = page.locator("#diagnosis-status").inner_text()
            if " · " in text:
                phases.add(text.split(" · ")[1])
            if " · completed · " in text or " · failed · " in text:
                break
            page.wait_for_timeout(200)
        expect(page.locator("#diagnosis-status")).to_contain_text("model · completed")
        assert {"loading", "running"} <= phases
        identifier = page.locator("#diagnosis-history").input_value()
        response = page.request.get(self.base + f"/api/diagnosis/jobs/{identifier}")
        assert response.ok
        job = response.json()
        record = PredictionRecord.model_validate(job["records"][0])
        assert record.run.backend_id == "transformers/Qwen/Qwen3-1.7B"
        assert record.run.revision == "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e"
        measurement = job["telemetry"][0]
        assert measurement["inference_error"] is None
        assert measurement["input_tokens"] > 0 and measurement["gpu_peak_allocated_bytes"] > 0
        for name in ("records.jsonl", "inputs.jsonl", "run.json", "telemetry.jsonl", "config.json"):
            response = page.request.get(
                self.base + f"/api/diagnosis/jobs/{identifier}/export/{name}"
            )
            assert response.ok
            (self.output / ("model-" + name)).write_bytes(response.body())
        self.report["model"] = {
            "revision": record.run.revision,
            "phases": sorted(phases),
            "input_tokens": measurement["input_tokens"],
            "output_tokens": measurement["output_tokens"],
            "valid_output": not (
                record.parse_errors or record.schema_errors or record.reference_errors
            ),
            "inference_error": measurement["inference_error"],
        }
        self.screenshot(page, "model.png", "#diagnosis-workspace")
        self.passed(
            "actual_gpu_loading_inference_cancellation_record_preservation", **self.report["model"]
        )

    def unavailable(self, browser, empty):
        with server(empty, self.output / "unavailable-server.log") as base:
            page = browser.new_page(viewport={"width": 390, "height": 844})
            self.watch(page)
            page.goto(base, wait_until="networkidle")
            expect(page.locator("#notice")).to_contain_text("Dataset unavailable")
            page.locator("#incidents-nav").click()
            expect(page.locator("#result-count")).to_have_text("UNAVAILABLE")
            page.locator("#incident-source").select_option("import")
            page.locator("#import-contract").select_option("input")
            page.locator("#import-text").fill(
                json.dumps(
                    {
                        "incident_id": "setup-failure",
                        "observations": [
                            {
                                "id": "log-1",
                                "kind": "log",
                                "text": "Application ready",
                                "details": {},
                            }
                        ],
                    }
                )
            )
            page.locator("#validate-paste").click()
            expect(page.locator(".incident-card")).to_have_count(1)
            page.locator(".incident-card").click()
            page.locator("#diagnosis-backend").select_option("model")
            page.locator("#diagnosis-run").click()
            expect(page.locator("#diagnosis-status")).to_contain_text(
                "model · failed", timeout=15000
            )
            expect(page.locator("#diagnosis-outcome")).to_contain_text("failed before a response")
            assert page.locator("#diagnosis-answer").inner_text() == ""
            page.locator("#comparison-nav").click()
            expect(page.locator("#comparison-notice")).to_contain_text(
                "Published baseline unavailable"
            )
            expect(page.locator("#comparison-content")).to_be_hidden()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            self.screenshot(page, "unavailable.png")
            page.close()
        self.passed(
            "missing_dataset_import_recovery_model_failure_without_fallback_unavailable_archive"
        )

    def run(self):
        before = inventory(self.project)
        sources = list((self.project / "src/logmind").rglob("*.py")) + list(
            (self.project / "src/logmind/web/static").glob("*")
        )
        sources += [
            self.project / name for name in ("pyproject.toml", "uv.lock", "scripts/check_web_ui.py")
        ]
        self.report["source_sha256"] = {
            path.relative_to(self.project).as_posix(): digest(path.read_bytes())
            for path in sources
            if "__pycache__" not in path.parts
        }
        self.report["environment"] = {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "playwright": importlib.metadata.version("playwright"),
        }
        with tempfile.TemporaryDirectory(prefix="logmind-web-acceptance-") as temporary:
            workspace = Path(temporary) / "workspace"
            for relative in ("data/frozen/v1", "experiments/reports/phase0", "experiments/configs"):
                shutil.copytree(self.project / relative, workspace / relative)
            empty = Path(temporary) / "empty"
            empty.mkdir()
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    headless=True, executable_path=self.browser_path
                )
                self.report["environment"]["chromium"] = browser.version
                try:
                    with server(workspace, self.output / "server.log") as base:
                        self.base = base
                        page = browser.new_page(viewport={"width": 1440, "height": 1080})
                        self.watch(page)
                        self.browse(page, workspace)
                        self.comparison_and_review(page)
                        if self.model:
                            self.model_run(page)
                        page.close()
                    # Reopen persisted data in a genuinely restarted server.
                    with server(workspace, self.output / "restarted-server.log") as base:
                        page = browser.new_page()
                        self.watch(page)
                        page.goto(base + "/#review", wait_until="networkidle")
                        page.locator("#review-history").select_option(self.review_id)
                        expect(page.locator("#review-summary")).to_contain_text("9/14 (64.3%)")
                        page.close()
                    self.passed("saved_review_survives_server_restart")
                    self.unavailable(browser, empty)
                    assert self.errors == [], self.errors
                finally:
                    browser.close()
        assert inventory(self.project) == before
        self.report["baseline_integrity"] = {
            "frozen_manifest_sha256": PHASE0_DATASET_SHA256,
            "archive_index_sha256": ARCHIVE_SHA256,
            "archive_files": len(before),
            "unchanged": True,
        }
        self.passed(
            "gold_allowlist_no_repairs_original_sealed_artifacts_unchanged_no_browser_errors",
            submissions=len(self.submissions),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--model",
        action="store_true",
        help="Also verify live pinned CUDA inference and UI cancellation",
    )
    parser.add_argument(
        "--browser-executable",
        help="Optional existing Chromium; default is Playwright's installed browser",
    )
    args = parser.parse_args()
    project = args.project.resolve()
    output = args.output or project / "experiments/runs/web-acceptance" / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:8]
    )
    output = output.resolve()
    for sealed in (project / "data/frozen", project / "experiments/reports"):
        if output.is_relative_to(sealed.resolve()):
            parser.error("Acceptance output cannot be inside frozen data or published reports")
    inventory(project)  # Invalid project roots fail before any output is created.
    output.mkdir(parents=True, exist_ok=False)
    acceptance = Acceptance(project, output, args.model, args.browser_executable)
    try:
        acceptance.run()
        acceptance.report["status"] = "passed"
    except Exception as error:
        acceptance.report.update(status="failed", error=f"{type(error).__name__}: {error}")
        raise
    finally:
        acceptance.report["completed_at_utc"] = datetime.now(UTC).isoformat()
        acceptance.report["artifacts_sha256"] = {
            path.name: digest(path.read_bytes()) for path in output.iterdir() if path.is_file()
        }
        (output / "report.json").write_text(json.dumps(acceptance.report, indent=2) + "\n")
        print(f"Acceptance report: {output / 'report.json'}", flush=True)


if __name__ == "__main__":
    main()
