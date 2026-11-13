"""Instance-local message adapter around the unchanged Phase 0 generation runtime."""

from logmind.local_model import LocalModel
from logmind.phase1_prompts import experiment_messages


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

    def predict(self, visible, run, variant):
        # One sequential experiment owns this model instance. No module globals are changed.
        original = self.base.tokenizer
        self.base.tokenizer = PresentationTokenizer(original, visible, variant)
        try:
            return self.base.predict(visible, run)
        finally:
            self.base.tokenizer = original
