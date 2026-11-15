import random

import pytest

from logmind.training_runtime import (
    adapter_parameters,
    add_adapter,
    epoch_groups,
    make_optimizer,
    save_checkpoint,
    train_group,
    validation_mode,
)


def test_epoch_shuffle_preserves_all_examples_and_the_two_example_tail():
    examples = list(range(50))
    groups = epoch_groups(examples, 1)
    assert [len(g) for g in groups] == [4] * 12 + [2]
    assert sorted(x for g in groups for x in g) == examples
    assert epoch_groups(examples, 1) == groups
    assert epoch_groups(examples, 2) != groups
    assert examples == list(range(50))


def test_real_peft_tail_scaling_frozen_base_save_reload_and_validation_rng(tmp_path):
    torch = pytest.importorskip("torch")
    peft = pytest.importorskip("peft")
    transformers = pytest.importorskip("transformers")
    np = pytest.importorskip("numpy")
    from copy import deepcopy

    from logmind.training_pilot import assistant_loss

    torch.manual_seed(42)
    config = transformers.Qwen3Config(
        vocab_size=37,
        hidden_size=16,
        intermediate_size=24,
        num_hidden_layers=1,
        num_attention_heads=2,
        num_key_value_heads=1,
        head_dim=8,
        eos_token_id=2,
        pad_token_id=0,
    )
    base = transformers.Qwen3ForCausalLM(config)
    base_state = {n: p.clone() for n, p in base.state_dict().items()}
    model = add_adapter(base, "a" * 40)
    manual = deepcopy(model)
    named = adapter_parameters(model)
    before = {n: p.detach().clone() for n, p in model.named_parameters()}
    optimizer = torch.optim.SGD([p for _, p in named], lr=0.1)
    other_optimizer = torch.optim.SGD([p for _, p in adapter_parameters(manual)], lr=0.1)
    examples = [
        {"incident_id": "one", "prompt_tokens": 3, "input_ids": [4, 5, 6, 7, 8, 9]},
        {"incident_id": "two", "prompt_tokens": 2, "input_ids": [8, 7, 6, 5, 4]},
    ]
    state = torch.get_rng_state()
    result = train_group(model, optimizer, examples, "cpu")
    assert len(result["microbatch_losses"]) == 2
    torch.set_rng_state(state)
    for example in examples:
        (
            assistant_loss(manual, torch.tensor([example["input_ids"]]), example["prompt_tokens"])
            / 2
        ).backward()
    torch.nn.utils.clip_grad_norm_([p for _, p in adapter_parameters(manual)], 1.0)
    other_optimizer.step()
    for (name, p), (_, expected) in zip(
        model.named_parameters(), manual.named_parameters(), strict=True
    ):
        torch.testing.assert_close(p, expected)
        if "lora_" not in name:
            assert torch.equal(p, before[name])
    assert any(not torch.equal(p, before[n]) for n, p in named)
    # A changed denominator of 4 would make this comparison fail on the tail.
    python_state, numpy_state, torch_state = (
        random.getstate(),
        np.random.get_state(),
        torch.get_rng_state(),
    )
    with validation_mode(model):
        assert not model.training
        random.random()
        np.random.random()
        torch.rand(3)
    assert model.training
    assert random.getstate() == python_state
    assert all(
        np.array_equal(x, y) for x, y in zip(np.random.get_state(), numpy_state, strict=True)
    )
    assert torch.equal(torch.get_rng_state(), torch_state)
    adam = make_optimizer(model)
    train_group(model, adam, examples, "cpu")
    assert all(s["step"].item() == 1 for s in adam.state.values())
    assert all(s["exp_avg"].dtype == torch.float32 for s in adam.state.values())
    with validation_mode(model):
        model(torch.tensor([[4, 5, 6]]), use_cache=False)
    train_group(model, adam, examples, "cpu")
    assert all(s["step"].item() == 2 for s in adam.state.values())
    pin = save_checkpoint(model, tmp_path / "adapter", {"scope": "tiny_random_cpu_test"})
    assert len(pin) == 64
    restored_base = transformers.Qwen3ForCausalLM(config)
    restored_base.load_state_dict(base_state)
    restored = peft.PeftModel.from_pretrained(restored_base, tmp_path / "adapter").eval()
    ids = torch.tensor([[4, 5, 6, 7]])
    with torch.no_grad():
        torch.testing.assert_close(
            model.eval()(ids, use_cache=False).logits, restored(ids, use_cache=False).logits
        )
    with pytest.raises(ValueError, match="already exists"):
        save_checkpoint(model, tmp_path / "adapter", {})
    bad = dict(examples[0], split="validation")
    with pytest.raises(ValueError, match="train only"):
        train_group(model, optimizer, [bad], "cpu")
    # Exercise the pinned prediction path with an actual tiny PEFT model/cache.
    # This is not a diagnosis-quality or full-model GPU experiment.
    from pathlib import Path

    from logmind.jsonl import read_incidents
    from logmind.local_model import LocalModel, read_config
    from logmind.model_pipeline import model_run_manifest

    class Tokenizer:
        eos_token_id = 2

        def apply_chat_template(self, *args, **kwargs):
            return "tiny test prompt"

        def __call__(self, *args, **kwargs):
            return transformers.BatchEncoding(
                {
                    "input_ids": torch.tensor([[4, 5, 6]]),
                    "attention_mask": torch.ones((1, 3), dtype=torch.long),
                }
            )

        def decode(self, *args, **kwargs):
            return "not JSON"

    project = Path(__file__).resolve().parents[1]
    runtime = object.__new__(LocalModel)
    runtime.config = read_config(
        project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    ).model_copy(update={"device": "cpu", "max_new_tokens": 3})
    runtime.torch, runtime.model, runtime.tokenizer = torch, restored, Tokenizer()
    runtime.environment = {"scope": "tiny_random_model_generation_test"}
    run = model_run_manifest(runtime.config, runtime, "a" * 64, "train")
    incident = read_incidents(project / "tests/fixtures/incident.jsonl")[0]
    with validation_mode(restored):
        record, measurement = runtime.predict(incident.to_prompt_input(), run)
    assert measurement["inference_error"] is None
    assert 0 < measurement["output_tokens"] <= 3 and record.parse_errors
