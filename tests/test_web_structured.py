"""Constrained showcase grammar rejects malformed strings and invented references."""

import json

import pytest

pytest.importorskip("lmformatenforcer")

from lmformatenforcer import CharacterLevelParserConfig, JsonSchemaParser  # noqa: E402

from logmind.schemas import Prediction  # noqa: E402
from logmind.web.jobs import STRUCTURED_OUTPUT_TOKENS  # noqa: E402
from logmind.web.structured import prediction_schema  # noqa: E402


def accepts(schema, text):
    parser = JsonSchemaParser(schema, CharacterLevelParserConfig(force_json_field_order=True))
    for char in text:
        if char not in parser.get_allowed_characters():
            return False
        parser = parser.add_character(char)
    return parser.can_end()


def test_json_grammar_escapes_strings_and_restricts_references(incident):
    visible = incident.to_prompt_input()
    schema = prediction_schema(visible)
    answer = {
        "incident_id": visible.incident_id,
        "category": "insufficient_evidence",
        "root_cause": "No supported failure established.",
        "evidence_ids": [visible.observations[0].id],
        "explanation": 'The supplied state says "Running".',
        "recommended_checks": ["Inspect the supplied status."],
        "uncertain": True,
    }
    raw = json.dumps(answer)
    assert accepts(schema, raw)
    assert Prediction.model_validate_json(raw).uncertain
    assert not accepts(schema, raw.replace(r"\"Running\"", '"Running"'))
    answer["incident_id"] = "invented-incident"
    assert not accepts(schema, json.dumps(answer))
    answer["incident_id"] = visible.incident_id
    answer["evidence_ids"] = ["invented-evidence"]
    assert not accepts(schema, json.dumps(answer))


def test_showcase_bounds_do_not_change_research_configuration(incident):
    from pathlib import Path

    schema = prediction_schema(incident.to_prompt_input())
    assert schema["additionalProperties"] is False
    assert schema["properties"]["explanation"]["maxLength"] == 480
    assert schema["properties"]["recommended_checks"]["maxItems"] == 3
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "experiments/configs/qwen3-1.7b-zero-shot-v1.json").read_text())
    assert config["max_new_tokens"] == 512
    assert STRUCTURED_OUTPUT_TOKENS == 2048
