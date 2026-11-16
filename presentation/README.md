# LogMind presentation

Twelve slides with speaker notes, designed for approximately 10–12 minutes plus questions.
Results are frozen on 2026-11-15.

- [Editable-text PowerPoint](logmind-phase2.pptx)
- [Matching PDF](logmind-phase2.pdf)
- [Speaker notes](speaker-notes.md)
- [Overview preview](overview.png)
- [Presenter Q&A](FAQ.md)
- [Method references and project evidence](REFERENCES.md)
- [Exact evidence JSON](evidence.json)
- [Full final report](../experiments/PHASE2_FINAL_REPORT.md)

The main finding is a test category-accuracy increase from 50% to 82%. It comes
with 44/50 valid outputs versus 45/50 base, 8/14 sampled unsupported-claim flags in
both arms, failed ambiguity abstention and slower observed unmerged-adapter
inference. The deck preserves those limitations and the strong historical rules
baseline. It does not describe the previously visible test as newly blinded, the
single-agent review as independent human review, or warm blocked timings as a
causally isolated speed comparison. Phase 3 is future work.

The PowerPoint contains native text/shapes and embedded chart images. Charts are
also exported as PNG/SVG in assets/. The PDF and per-slide previews use the same
content/geometry. All 12 slides have speaker notes. The overview was visually
inspected; bounds and artifact/page counts are checked in build-verification.json.

## Rebuild

Keep presentation dependencies isolated from the locked model environment:

```bash
uv run --no-project --python 3.12.13 \
  --with python-pptx==1.0.2 --with matplotlib==3.11.2 --with pillow==13.0.0 \
  python presentation/build.py
```

Run from the repository root. The builder reads evidence.json and never launches
model inference or modifies dataset/model settings. Scientific charts use the
measured values, not generated mock data. SHA256SUMS pins the delivered artifacts
and sources; rebuilds can have different PDF/ZIP metadata timestamps.

For a live demonstration, the workbench now offers the selected epoch-2 LoRA
backend and an opt-in read-only Kubernetes collector. Follow the
[showcase guide](../docs/WEB_UI.md#live-kubernetes-showcase). Select the trained
backend explicitly. The structured JSON showcase mode uses separate constrained
decoding; the original research decoder remains available. Live snapshots are unscored
and separate from the frozen evaluation presented in this deck.

The live workbench also applies a separate minimum-category evidence check. It
rejects the observed unsupported crash/scheduling claims on running containers
and preserves original model outputs. This application screen is not retraining
or a new measured accuracy result; see the web guide for limits and provenance.

The current live workbench defaults to the new **LoRA v2 · structured JSON ·
abstention trained** backend. Its separate [v2 result report](../experiments/ABSTENTION_V2_REPORT.md)
compares 35/36 with the original adapter's 18/36 on the new synthetic dataset.
The deck's original Phase 2 50-case results are unchanged; do not mix these sets.
The saved real staging replay now produces an abstention, with an exposed text
length limit. V2 still has factual-support limitations in its explanations.
