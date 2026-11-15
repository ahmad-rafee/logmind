"""Train-only, disposable LoRA memory pilot; no evaluation or adapter checkpoint."""

import importlib.metadata
import platform
import resource
import shutil
from pathlib import Path
from time import perf_counter

from logmind.freezing import verify_frozen
from logmind.jsonl import read_incidents
from logmind.local_model import MemoryMonitor, read_config
from logmind.phase1 import save, sha
from logmind.phase1_final import DATA_PIN, MODEL_PIN
from logmind.prompts import messages
from logmind.schemas import Prediction

PILOT = {
    "experiment_id": "phase2-lora-memory-v1",
    "rank": 8,
    "alpha": 16,
    "dropout": 0.05,
    "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    "optimizer": "adamw_fp32_adapters",
    "learning_rate": 0.0002,
    "weight_decay": 0.0,
    "batch_size": 1,
    "gradient_accumulation": 4,
    "optimizer_steps": 3,
    "max_sequence_tokens": 8192,
    "gradient_checkpointing": "non_reentrant",
    "loss": "assistant_only_next_token_cross_entropy",
    "context_selection": False,
    "quantization": False,
    "seed": 42,
    "minimum_free_headroom_bytes": 536870912,
}


def training_target(incident):
    """Gold is a supervised answer only; prompt construction still receives PromptInput."""
    target = Prediction(
        incident_id=incident.id,
        category=incident.category,
        root_cause=incident.root_cause,
        evidence_ids=list(dict.fromkeys(e.observation_id for e in incident.evidence)),
        explanation=incident.root_cause
        + (" Supporting excerpts: " if incident.evidence else "")
        + "; ".join(f"{e.observation_id}: {e.excerpt}" for e in incident.evidence),
        recommended_checks=incident.expected_actions,
        uncertain=incident.category == "insufficient_evidence",
    )
    target.validate_against(incident.to_prompt_input())
    return target.model_dump_json()


def encode_example(incident, tokenizer):
    if incident.split != "train":
        raise ValueError("The memory pilot accepts only train examples")
    prompt = tokenizer.apply_chat_template(
        messages(incident.to_prompt_input()),
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    target = training_target(incident)
    # Append only the answer and the native end-of-turn token. The prompt already
    # contains Qwen's empty no-thinking preamble, exactly as during inference.
    prompt_ids = tokenizer.encode(prompt, add_special_tokens=False)
    completion_ids = tokenizer.encode(target, add_special_tokens=False) + [tokenizer.eos_token_id]
    if not prompt_ids or not completion_ids or tokenizer.eos_token_id is None:
        raise ValueError("Empty training example or missing EOS token")
    ids = prompt_ids + completion_ids
    if len(ids) > PILOT["max_sequence_tokens"]:
        raise ValueError(f"Training sequence has {len(ids)} tokens; truncation is forbidden")
    return {
        "incident_id": incident.id,
        "scenario_id": incident.scenario_id,
        "prompt_tokens": len(prompt_ids),
        "completion_tokens": len(completion_ids),
        "sequence_tokens": len(ids),
        "input_ids": ids,
        "target": target,
    }


def assistant_loss(model, input_ids, prompt_tokens):
    """Equivalent to shifted CE with all prompt labels set to -100.

    Qwen's logits_to_keep omits the ignored prompt vocabulary projections; all
    prompt hidden states still participate in attention and backpropagation.
    """
    import torch

    positions = torch.arange(prompt_tokens - 1, input_ids.shape[1] - 1, device=input_ids.device)
    output = model(input_ids=input_ids, use_cache=False, logits_to_keep=positions)
    return torch.nn.functional.cross_entropy(
        output.logits.reshape(-1, output.logits.shape[-1]).float(),
        input_ids[:, prompt_tokens:].reshape(-1),
    )


def run_pilot(project: Path, output: Path):
    """Measure full optimizer steps on the longest train sequence; preserve failures."""
    project, output = project.resolve(), output.resolve()
    if output.exists():
        raise ValueError("Pilot output must be a new directory")
    if any(output.is_relative_to(project / p) for p in ("data", "experiments/reports", "src")):
        raise ValueError("Pilot output cannot be inside data, reports or source")
    dataset = project / "data/frozen/v1"
    # Integrity only; selection and tokenization below read train only.
    verify_frozen(dataset, DATA_PIN)
    model_path = project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    if sha(model_path.read_bytes()) != MODEL_PIN:
        raise ValueError("Base model configuration differs from the fixed reference")
    config = read_config(model_path)
    output.mkdir(parents=True)
    snapshot = output / "reproduction"
    snapshot.mkdir()
    paths = [
        *sorted((project / "src/logmind").rglob("*.py")),
        *(
            project / p
            for p in (
                "pyproject.toml",
                "uv.lock",
                ".python-version",
                "experiments/PHASE2_MEMORY_PROTOCOL.md",
                "experiments/configs/qwen3-1.7b-zero-shot-v1.json",
                "data/frozen/v1/train.jsonl",
            )
        ),
    ]
    pins = {}
    for path in paths:
        relative = path.relative_to(project)
        destination = snapshot / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)
        pins[str(relative)] = sha(path.read_bytes())
    result = {
        "status": "preparing",
        "settings": PILOT,
        "source_and_input_sha256": pins,
        "dataset_manifest_sha256": DATA_PIN,
        "model_config_sha256": MODEL_PIN,
        "scope": "Train-only disposable memory pilot, not a quality experiment",
        "adapter_saved": False,
        "measurements": [],
    }
    save(output / "result.json", result)
    stage = "runtime_import"
    try:
        import torch
        from peft import LoraConfig, get_peft_model
        from transformers import AutoModelForCausalLM, AutoTokenizer, set_seed

        if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
            raise ValueError("Pilot requires a BF16-capable CUDA GPU")
        torch.set_num_threads(config.threads)
        set_seed(PILOT["seed"])
        result["environment"] = {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "packages": {
                p: importlib.metadata.version(p)
                for p in ("torch", "transformers", "peft", "accelerate", "psutil")
            },
            "gpu": torch.cuda.get_device_name(),
            "cuda": torch.version.cuda,
            "threads": config.threads,
        }
        free, total = torch.cuda.mem_get_info()
        result["initial_cuda_free_bytes"], result["cuda_total_bytes"] = free, total
        stage = "train_token_audit"
        tokenizer = AutoTokenizer.from_pretrained(
            config.model_id,
            revision=config.tokenizer_revision,
            trust_remote_code=False,
            local_files_only=True,
        )
        examples = [encode_example(i, tokenizer) for i in read_incidents(dataset / "train.jsonl")]
        longest = max(examples, key=lambda e: (e["sequence_tokens"], e["incident_id"]))
        save(
            output / "token-audit.json",
            [{k: v for k, v in e.items() if k not in ("input_ids", "target")} for e in examples],
        )
        save(output / "longest-train-example.json", longest)
        result["train_examples"] = len(examples)
        result["longest_example"] = {
            k: v for k, v in longest.items() if k not in ("input_ids", "target")
        }
        stage = "model_load"
        torch.cuda.reset_peak_memory_stats()
        model = AutoModelForCausalLM.from_pretrained(
            config.model_id,
            revision=config.revision,
            torch_dtype=torch.bfloat16,
            attn_implementation="sdpa",
            trust_remote_code=False,
            local_files_only=True,
        ).to("cuda")
        model.config.use_cache = False
        model = get_peft_model(
            model,
            LoraConfig(
                r=PILOT["rank"],
                lora_alpha=PILOT["alpha"],
                lora_dropout=PILOT["dropout"],
                target_modules=PILOT["target_modules"],
                bias="none",
                task_type="CAUSAL_LM",
            ),
        )
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.train()
        parameters = [(name, p) for name, p in model.named_parameters() if p.requires_grad]
        if not parameters or any("lora_" not in name for name, _ in parameters):
            raise ValueError("Only LoRA adapters may be trainable")
        if any(p.dtype != torch.float32 for _, p in parameters):
            raise ValueError("This pilot requires FP32 adapter/optimizer state")
        result["trainable_parameters"] = sum(p.numel() for _, p in parameters)
        result["total_parameters"] = sum(p.numel() for p in model.parameters())
        result["trainable_names"] = [name for name, _ in parameters]
        initial = {name: p.detach().cpu().clone() for name, p in parameters}
        optimizer = torch.optim.AdamW(
            [p for _, p in parameters],
            lr=PILOT["learning_rate"],
            weight_decay=PILOT["weight_decay"],
            foreach=False,
        )
        ids = torch.tensor([longest["input_ids"]], device="cuda")
        result["load_peak_allocated_bytes"] = torch.cuda.max_memory_allocated()
        result["load_peak_reserved_bytes"] = torch.cuda.max_memory_reserved()
        save(output / "result.json", result)
        for step in range(PILOT["optimizer_steps"]):
            stage = f"optimizer_step_{step + 1}"
            result.update(status="running", current_stage=stage)
            save(output / "result.json", result)
            optimizer.zero_grad(set_to_none=True)
            torch.cuda.synchronize()
            torch.cuda.reset_peak_memory_stats()
            start = perf_counter()
            losses = []
            with MemoryMonitor() as monitor:
                for _ in range(PILOT["gradient_accumulation"]):
                    loss = assistant_loss(model, ids, longest["prompt_tokens"])
                    if not torch.isfinite(loss).item():
                        raise ValueError("Nonfinite training loss")
                    losses.append(loss.item())
                    (loss / PILOT["gradient_accumulation"]).backward()
                    del loss
                norm = torch.nn.utils.clip_grad_norm_([p for _, p in parameters], 1.0)
                if not torch.isfinite(norm).item() or norm.item() <= 0:
                    raise ValueError("Missing, zero or nonfinite adapter gradients")
                optimizer.step()
                torch.cuda.synchronize()
            result["measurements"].append(
                {
                    "optimizer_step": step + 1,
                    "microbatch_losses": losses,
                    "gradient_norm_before_clip": norm.item(),
                    "elapsed_seconds": perf_counter() - start,
                    "gpu_peak_allocated_bytes": torch.cuda.max_memory_allocated(),
                    "gpu_peak_reserved_bytes": torch.cuda.max_memory_reserved(),
                    "cuda_free_bytes_after_step": torch.cuda.mem_get_info()[0],
                    "peak_rss_bytes": monitor.peak,
                }
            )
            save(output / "result.json", result)
        delta = sum(
            (p.detach().cpu() - initial[name]).square().sum().item() for name, p in parameters
        )
        if not 0 < delta < float("inf") or any(
            not torch.isfinite(p).all().item() for _, p in parameters
        ):
            raise ValueError("Adapters did not update with finite values")
        result["adapter_update_squared_l2"] = delta
        peak = max(
            result["load_peak_reserved_bytes"],
            *(m["gpu_peak_reserved_bytes"] for m in result["measurements"]),
        )
        # Conservative budget: hold all initial external CUDA allocations constant.
        headroom = free - peak
        result["estimated_peak_headroom_bytes"] = headroom
        result["decision"] = (
            "bf16_lora_feasible"
            if headroom >= PILOT["minimum_free_headroom_bytes"]
            else "bf16_lora_completed_but_headroom_insufficient"
        )
        result["status"] = "complete"
    except Exception as exc:
        result.update(
            status="failed", failed_stage=stage, error_type=type(exc).__name__, error=str(exc)
        )
        if "torch" in locals() and torch.cuda.is_initialized():
            result["failure_peak_allocated_bytes"] = torch.cuda.max_memory_allocated()
            result["failure_peak_reserved_bytes"] = torch.cuda.max_memory_reserved()
            result["failure_cuda_free_bytes"] = torch.cuda.mem_get_info()[0]
        save(output / "result.json", result)
        raise
    finally:
        result["process_lifetime_peak_rss_bytes"] = (
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
        )
        save(output / "result.json", result)
    return result
