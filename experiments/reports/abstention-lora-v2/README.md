# Abstention LoRA v2 evidence archive

This sealed archive preserves raw validation/test predictions, telemetry, category
metrics, separate application checks, validation-only checkpoint selection,
training traces, complete source/input snapshots, execution locks, and CPU
analysis. It contains no new Qwen model weights and no live workplace snapshots.
The three local new adapter tensors and original control tensor are identified
in adapter-retention.json. A Git clone alone does not contain these tensors.

The original dataset is synthetic, with shared families and related views.
Authoring/review saw test gold; this is not blinded or independent production
validation. Read the captured training protocol before interpreting metrics.
Application checks do not replace model predictions in the primary scores.

Do not execute/install Python inside this sealed directory: caches would change
its inventory. Reproduce only from a writable copy. The exact locked source,
dependency, and data tree is in reproduction/. Restore its paths into a writable
checkout containing exactly the captured source modules (avoid overlaying extra
modules from a newer checkout), copy the archived run into its experiments/runs/, and
restore the original adapter directory using original-adapter-metadata/ plus
the retained tensor at its recorded path. Restore any new checkpoint tensors
needed for adapter verification/inference using adapter-retention.json.
Nested checkpoint SHA256SUMS include tensors deliberately excluded from Git;
they validate after restoration, not directly inside the sealed metadata copies.

In the writable run copy, relocate request.json's project path to the restored
checkout; retain its input hashes, lock bytes, and all model records unchanged.
Install the captured dependencies and use analysis-sources/report_abstention_v2.py
with --root pointing to the writable run and a new --output. It recomputes metrics
and selection evidence without loading model weights. Lock verification checks
the retained original adapter hash, so its tensor must be restored even for this
CPU audit. Base Hugging Face weights are needed only for actual model inference.
The archive and original run remain unchanged by this reproduction.
