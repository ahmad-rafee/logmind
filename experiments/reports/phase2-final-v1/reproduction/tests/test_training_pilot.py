import json
from pathlib import Path

import pytest

from logmind.jsonl import read_incidents
from logmind.schemas import Prediction
from logmind.training_pilot import PILOT, assistant_loss, encode_example, run_pilot, training_target

PROJECT = Path(__file__).resolve().parents[1]


class CharacterTokenizer:
    eos_token_id = 1

    def apply_chat_template(self, chat, **kwargs):
        assert kwargs == {
            "tokenize": False,
            "add_generation_prompt": True,
            "enable_thinking": False,
        }
        return json.dumps(chat)

    def encode(self, text, add_special_tokens):
        assert add_special_tokens is False
        return [ord(c) for c in text]


def test_supervision_stays_out_of_prompt_and_targets_validate():
    rows = read_incidents(PROJECT / "data/frozen/v1/train.jsonl")
    for row in rows:
        target = Prediction.model_validate_json(training_target(row))
        target.validate_against(row.to_prompt_input())
        assert target.uncertain == (row.category == "insufficient_evidence")
    row = rows[1]
    example = encode_example(row, CharacterTokenizer())
    prompt = "".join(chr(i) for i in example["input_ids"][: example["prompt_tokens"]])
    user = json.loads(json.loads(prompt)[1]["content"])
    assert set(user) == {"incident_id", "observations"}
    assert "scenario_id" not in user and "category" not in user
    completion = example["input_ids"][example["prompt_tokens"] :]
    assert completion[-1] == 1
    assert "".join(chr(i) for i in completion[:-1]) == training_target(row)


def test_pilot_rejects_nontrain_overlength_and_protected_outputs(tmp_path, monkeypatch):
    row = read_incidents(PROJECT / "data/frozen/v1/train.jsonl")[1]
    with pytest.raises(ValueError, match="only train"):
        encode_example(row.model_copy(update={"split": "test"}), CharacterTokenizer())
    monkeypatch.setitem(PILOT, "max_sequence_tokens", 10)
    with pytest.raises(ValueError, match="truncation is forbidden"):
        encode_example(row, CharacterTokenizer())
    with pytest.raises(ValueError, match="new directory"):
        run_pilot(PROJECT, tmp_path)
    for path in ("data/forbidden", "experiments/reports/forbidden", "src/forbidden"):
        with pytest.raises(ValueError, match="inside data, reports or source"):
            run_pilot(PROJECT, PROJECT / path)
        assert not (PROJECT / path).exists()


def test_actual_qwen_answer_only_projection_matches_masked_loss_and_gradients():
    torch = pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    torch.manual_seed(42)
    model = transformers.Qwen3ForCausalLM(
        transformers.Qwen3Config(
            vocab_size=37,
            hidden_size=16,
            intermediate_size=24,
            num_hidden_layers=1,
            num_attention_heads=2,
            num_key_value_heads=1,
            head_dim=8,
            attention_dropout=0.0,
        )
    ).train()
    ids = torch.tensor([[4, 5, 6, 7, 8, 9]])
    prompt_tokens = 3
    labels = ids.clone()
    labels[:, :prompt_tokens] = -100
    full = model(input_ids=ids, labels=labels, use_cache=False).loss
    full.backward()
    gradients = {name: p.grad.clone() for name, p in model.named_parameters()}
    model.zero_grad(set_to_none=True)
    projected = assistant_loss(model, ids, prompt_tokens)
    torch.testing.assert_close(projected, full)
    projected.backward()
    for name, p in model.named_parameters():
        torch.testing.assert_close(p.grad, gradients[name], atol=1e-6, rtol=1e-5)
