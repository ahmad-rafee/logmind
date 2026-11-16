"""Recompute completed v2 experiment evidence on CPU; never runs model inference."""

import argparse
import json
from pathlib import Path

from logmind.abstention_training import ARMS, select_checkpoint, summarize, verify_prepared
from logmind.jsonl import read_incidents, read_jsonl
from logmind.phase1 import sha
from logmind.pipeline import evaluate_files
from logmind.schemas import PredictionRecord
from logmind.web.evidence_check import digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("experiments/runs/abstention-lora-v2"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.root
    if json.loads((root / "progress.json").read_bytes())["status"] != "complete":
        parser.error("Run must be complete")
    if args.output.exists():
        parser.error("Analysis output must be new")
    verify_prepared(root)
    selection = json.loads((root / "selection.json").read_bytes())
    evidence = {
        "execution_lock_sha256": sha((root / "lock.json").read_bytes()),
        "selection_sha256": sha((root / "selection.json").read_bytes()),
        "selected_epoch": selection["selected_epoch"],
        "selected_checkpoint": selection["checkpoint"],
        "selected_tensor_sha256": selection["tensor_sha256"],
        "validation": {},
        "test": {},
    }
    for split, arms in (
        ("validation", ("epoch-1", "epoch-2", "epoch-3", "base", "old-lora")),
        ("test", ARMS),
    ):
        incidents = read_incidents(root / f"{split}.jsonl")
        for arm in arms:
            directory = root / split / arm
            records = list(read_jsonl(directory / "records.jsonl", PredictionRecord))
            summary = summarize(incidents, records)
            stored = json.loads((directory / "summary.json").read_bytes())
            assert all(stored[k] == v for k, v in summary.items())
            metrics, _ = evaluate_files(root / f"{split}.jsonl", directory / "records.jsonl")
            assert metrics == json.loads((directory / "metrics.json").read_bytes())
            summary["category_correct"] = metrics["correct"]
            summary["category_accuracy"] = metrics["accuracy"]
            summary["records_sha256"] = sha((directory / "records.jsonl").read_bytes())
            summary["baseline_only"] = summarize(
                [i for i in incidents if i.variant_tags == ["baseline"]],
                [
                    r
                    for i, r in zip(incidents, records, strict=True)
                    if i.variant_tags == ["baseline"]
                ],
            )
            measurements = json.loads((directory / "telemetry.json").read_bytes())
            assert len(measurements) == 36
            summary["inference_errors"] = sum(
                m["inference_error"] is not None for m in measurements
            )
            evidence[split][arm] = summary
    selected = select_checkpoint({e: evidence["validation"][f"epoch-{e}"] for e in (1, 2, 3)})
    assert selected == selection["selected_epoch"]
    old, new = evidence["test"]["old-lora"], evidence["test"]["new-lora"]
    checks = {
        "fewer_normal_target_abstention_failures": new["normal_target_n"]
        - new["normal_correct_abstentions"]
        < old["normal_target_n"] - old["normal_correct_abstentions"],
        "normal_false_failure_claims_not_higher": new["normal_false_failure_claims"]
        <= old["normal_false_failure_claims"],
        "failure_retention_and_floor": new["failure_correct"] >= max(12, old["failure_correct"]),
        "abstention_floor": new["abstention_correct"] >= 12,
        "invalid_outputs_not_higher": new["valid"] >= old["valid"],
    }
    evidence["preregistered_checks"] = checks
    evidence["behavioral_improvement_criterion_met"] = all(checks.values())
    training = json.loads((root / "train-progress.json").read_bytes())
    evidence["training"] = {
        k: training[k] for k in ("optimizer_steps", "trainable_parameters", "adapter_delta_squared")
    }
    evidence["training"].update(
        microbatches=len(training["microbatches"]),
        max_gpu_allocated_bytes=max(s["gpu_peak_allocated_bytes"] for s in training["steps"]),
        max_gpu_reserved_bytes=max(s["gpu_peak_reserved_bytes"] for s in training["steps"]),
    )
    review_path = root / "manual-baseline-review.json"
    if review_path.exists():
        review = json.loads(review_path.read_bytes())
        if review["status"] != "complete":
            raise ValueError("Supplementary review is incomplete")
        cases = {
            i.id: i for i in read_incidents(root / "test.jsonl") if i.variant_tags == ["baseline"]
        }
        expected = {(arm, identifier) for arm in ARMS for identifier in cases}
        if (
            len(review["rows"]) != len(expected)
            or {(r["arm"], r["incident_id"]) for r in review["rows"]} != expected
        ):
            raise ValueError("Supplementary review membership differs")
        for arm in ARMS:
            records = {
                r.incident_id: r
                for r in read_jsonl(root / "test" / arm / "records.jsonl", PredictionRecord)
            }
            for row in (r for r in review["rows"] if r["arm"] == arm):
                if row["record_sha256"] != digest(records[row["incident_id"]]) or row[
                    "input_sha256"
                ] != digest(cases[row["incident_id"]].to_prompt_input()):
                    raise ValueError("Review input/output identity differs")
        evidence["supplementary_review"] = {
            k: review[k]
            for k in (
                "reviewer",
                "reviewer_type",
                "date",
                "sample_policy",
                "limitations",
                "summaries",
            )
        }
        evidence["supplementary_review"]["sha256"] = sha(review_path.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, indent=2) + "\n")
    for split in ("validation", "test"):
        for arm, row in evidence[split].items():
            print(
                split,
                arm,
                "category",
                row["category_correct"],
                "failure",
                row["failure_correct"],
                "abstention",
                row["abstention_correct"],
                "valid",
                row["valid"],
                "normal_false_claims",
                row["normal_false_failure_claims"],
            )
    print("PREREGISTERED", checks)


if __name__ == "__main__":
    main()
