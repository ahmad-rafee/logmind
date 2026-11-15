"""Interactive-only constrained generation; historical research decoding is unchanged."""

import hashlib
import importlib.metadata
import json

from logmind.local_model import LocalModel
from logmind.schemas import Prediction, PromptInput

BOUNDS = {
    "root_cause": 240,
    "explanation": 480,
    "recommended_check": 180,
    "evidence_ids": 6,
    "recommended_checks": 3,
}


def prediction_schema(visible: PromptInput) -> dict:
    schema = Prediction.model_json_schema()
    fields = schema["properties"]
    fields["incident_id"] = {"type": "string", "enum": [visible.incident_id]}
    for name in ("root_cause", "explanation"):
        fields[name].pop("pattern", None)
        fields[name]["maxLength"] = BOUNDS[name]
    fields["evidence_ids"].update(
        items={"type": "string", "enum": [o.id for o in visible.observations]},
        maxItems=BOUNDS["evidence_ids"],
    )
    fields["recommended_checks"]["maxItems"] = BOUNDS["recommended_checks"]
    item = fields["recommended_checks"]["items"]
    item.pop("pattern", None)
    item["maxLength"] = BOUNDS["recommended_check"]
    return schema


class _Generation:
    """Supply a per-incident token filter without modifying the loaded PEFT model."""

    def __init__(self, model, tokenizer):
        from lmformatenforcer.integrations.transformers import build_token_enforcer_tokenizer_data

        self.model = model
        self.tokenizer_data = build_token_enforcer_tokenizer_data(tokenizer)
        self.schema = None

    def generate(self, **kwargs):
        from lmformatenforcer import CharacterLevelParserConfig, JsonSchemaParser
        from lmformatenforcer.integrations.transformers import (
            build_transformers_prefix_allowed_tokens_fn,
        )

        parser = JsonSchemaParser(
            self.schema,
            CharacterLevelParserConfig(
                force_json_field_order=True,
                max_consecutive_whitespaces=1,
            ),
        )
        prefix = build_transformers_prefix_allowed_tokens_fn(self.tokenizer_data, parser)
        return self.model.generate(**kwargs, prefix_allowed_tokens_fn=prefix)


class StructuredRuntime(LocalModel):
    def __init__(self, runtime: LocalModel):
        # Reuse the already verified weights and the baseline's inference/telemetry path.
        # Only this worker-local facade changes generation; LocalModel is untouched.
        self.__dict__.update(runtime.__dict__)
        self.model = _Generation(runtime.model, runtime.tokenizer)
        self.environment = {
            **runtime.environment,
            "structured_decoder": "lm-format-enforcer",
            "structured_decoder_version": importlib.metadata.version("lm-format-enforcer"),
            "structured_bounds": BOUNDS,
            "structured_field_order": True,
            "structured_max_consecutive_whitespaces": 1,
        }

    def predict(self, incident, run, reset_peak_memory=True):
        self.model.schema = prediction_schema(incident)
        record, telemetry = super().predict(incident, run, reset_peak_memory)
        telemetry["structured_schema_sha256"] = hashlib.sha256(
            json.dumps(self.model.schema, sort_keys=True).encode()
        ).hexdigest()
        return record, telemetry
