"""Instance-local message adapter around the unchanged Phase 0 generation runtime."""

from time import perf_counter

from logmind.local_model import LocalModel
from logmind.phase1_prompts import experiment_messages, presentation_input


class PresentationTokenizer:
    """Delegate tokenization/decoding unchanged; replace only the chat message representation."""

    def __init__(self, tokenizer, visible, variant):
        self.tokenizer = tokenizer
        self.visible = visible
        self.variant = variant

    def apply_chat_template(self, baseline_messages, **kwargs):
        return self.tokenizer.apply_chat_template(
            experiment_messages(self.visible, self.variant), **kwargs
        )

    def __call__(self, *args, **kwargs):
        return self.tokenizer(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self.tokenizer, name)


class PresentationModel:
    def __init__(self, config):
        self.base = LocalModel(config)
        self.environment = self.base.environment

    def predict(self, visible, run, variant, reset_peak_memory=True):
        # One sequential experiment owns this model instance. No module globals are changed.
        start = perf_counter()
        visible, base_variant = presentation_input(visible, variant)
        selection_seconds = perf_counter() - start if variant.startswith("selected-") else 0.0
        original = self.base.tokenizer
        self.base.tokenizer = PresentationTokenizer(original, visible, base_variant)
        try:
            if reset_peak_memory:
                record, telemetry = self.base.predict(visible, run)
            else:
                record, telemetry = self.base.predict(visible, run, reset_peak_memory=False)
            record.elapsed_seconds += selection_seconds
            telemetry["elapsed_seconds"] = record.elapsed_seconds
            telemetry["selection_seconds"] = selection_seconds
            telemetry["generated_tokens_per_second"] = (
                telemetry["output_tokens"] / record.elapsed_seconds
            )
            return record, telemetry
        finally:
            self.base.tokenizer = original
