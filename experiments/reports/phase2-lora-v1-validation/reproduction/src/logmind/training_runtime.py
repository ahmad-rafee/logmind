"""Optional PEFT update/checkpoint primitives shared by the runner and real-model tests."""

import random
from contextlib import contextmanager

from logmind.phase1 import save, sha
from logmind.phase1_final import inventory
from logmind.training_pilot import assistant_loss
from logmind.training_plan import SETTINGS


def epoch_groups(examples, epoch):
    ordered = list(examples)
    random.Random(SETTINGS["seed"] + epoch - 1).shuffle(ordered)
    size = SETTINGS["gradient_accumulation"]
    return [ordered[start : start + size] for start in range(0, len(ordered), size)]


def add_adapter(model, revision):
    from peft import LoraConfig, get_peft_model

    model.config.use_cache = False
    model = get_peft_model(
        model,
        LoraConfig(
            r=SETTINGS["rank"],
            lora_alpha=SETTINGS["alpha"],
            lora_dropout=SETTINGS["dropout"],
            target_modules=SETTINGS["target_modules"],
            bias="none",
            task_type="CAUSAL_LM",
            revision=revision,
        ),
    )
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.train()
    adapter_parameters(model)
    return model


def adapter_parameters(model):
    import torch

    named = [(name, p) for name, p in model.named_parameters() if p.requires_grad]
    if not named or any("lora_" not in name or p.dtype != torch.float32 for name, p in named):
        raise ValueError("Only FP32 LoRA parameters may train")
    return named


def make_optimizer(model):
    import torch

    return torch.optim.AdamW(
        [p for _, p in adapter_parameters(model)],
        lr=SETTINGS["learning_rate"],
        betas=tuple(SETTINGS["betas"]),
        eps=SETTINGS["eps"],
        weight_decay=SETTINGS["weight_decay"],
        foreach=False,
    )


def train_group(model, optimizer, examples, device, on_loss=lambda *_: None):
    """Average by actual group size, including the two-example epoch tail."""
    import torch

    if not examples:
        raise ValueError("Empty accumulation group")
    params = [p for _, p in adapter_parameters(model)]
    if {id(p) for g in optimizer.param_groups for p in g["params"]} != {id(p) for p in params}:
        raise ValueError("Optimizer must contain exactly the trainable adapters")
    optimizer.zero_grad(set_to_none=True)
    losses = []
    for example in examples:
        if example.get("split", "train") != "train":
            raise ValueError("Gradient examples must be train only")
        ids = torch.tensor([example["input_ids"]], device=device)
        loss = assistant_loss(model, ids, example["prompt_tokens"])
        if not torch.isfinite(loss).item():
            raise ValueError("Nonfinite training loss")
        losses.append(loss.item())
        on_loss(example["incident_id"], losses[-1])
        (loss / len(examples)).backward()
        del loss, ids
    if any(p.grad is None for p in params):
        raise ValueError("Missing adapter gradients")
    norm = torch.nn.utils.clip_grad_norm_(params, SETTINGS["max_grad_norm"])
    if not torch.isfinite(norm).item():
        raise ValueError("Nonfinite adapter gradients")
    optimizer.step()
    if not torch.stack([torch.isfinite(p).all() for p in params]).all().item():
        raise ValueError("Nonfinite adapter parameters")
    return {"microbatch_losses": losses, "gradient_norm_before_clip": norm.item()}


@contextmanager
def validation_mode(model):
    """Validation must neither consume training RNG nor change the next dropout step."""
    import numpy as np
    import torch

    python_state, numpy_state = random.getstate(), np.random.get_state()
    training = model.training
    devices = [next(model.parameters()).device.index] if next(model.parameters()).is_cuda else []
    try:
        with torch.random.fork_rng(devices=devices):
            model.eval()
            yield
    finally:
        random.setstate(python_state)
        np.random.set_state(numpy_state)
        model.train(training)


def save_checkpoint(model, output, metadata):
    """Save only the adapter and verify its tensors against RAM before validation."""
    from peft import get_peft_model_state_dict
    from safetensors.torch import load_file

    if output.exists():
        raise ValueError("Checkpoint already exists; resume/overwrite is unsupported")
    model.save_pretrained(output, safe_serialization=True)
    saved = load_file(str(output / "adapter_model.safetensors"))
    current = get_peft_model_state_dict(model)
    if set(saved) != set(current) or any(
        not saved[k].equal(current[k].detach().cpu()) for k in saved
    ):
        raise ValueError("Saved checkpoint differs from in-memory adapter")
    save(output / "manifest.json", metadata)
    files = sorted(p for p in output.rglob("*") if p.is_file())
    (output / "SHA256SUMS").write_text(
        "".join(f"{sha(p.read_bytes())}  {p.relative_to(output).as_posix()}\n" for p in files)
    )
    pin = sha((output / "SHA256SUMS").read_bytes())
    inventory(output, pin)
    return pin
