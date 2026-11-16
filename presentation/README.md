# LogMind: Teaching Small Language Models When Not to Diagnose

Refined 16 November 2026: **12 slides, approximately 11 minutes including a short
demo**, plus questions. The deck centers on one question: **Can a small language model diagnose Kubernetes
failures without inventing problems when evidence is insufficient?** The unscored
staging failure appears on slide 2 to motivate the experiments, although it was
observed after Study A.

- [Editable PowerPoint](logmind-phase2.pptx)
- [Matching PDF](logmind-phase2.pdf)
- [Speaker notes with timing and sources](speaker-notes.md)
- [Slide overview](overview.png)
- [75-second demo and fallback](DEMO.md)
- [Presenter Q&A](FAQ.md)
- [References and evidence](REFERENCES.md)

The original filenames remain stable. Slide text and diagrams are editable native
PowerPoint objects; measured charts are embedded images with PNG/SVG originals
in assets/. Each slide has notes. The PDF/previews use the same content and layout
specification, with Liberation Sans metrics matching native Arial closely.

## Four-act presentation

| Act | Slides | Purpose |
| --- | --- | --- |
| I — The problem | 1–3 | Research question, unsupported crash example, evidence-to-diagnosis flow |
| II — The initial experiment | 4–5 | Experimental controls, adaptation versus observed factual reliability |
| III — The correction | 6–9 | Supported diagnosis, abstention training, matched results, residual errors |
| IV — Demonstration and conclusions | 10–12 | Same-input replay, inference-cost limitations, bounded lessons and next experiments |

| Research question | Evidence |
| --- | --- |
| Does parameter-efficient adaptation improve task performance? | Study A: 25/50 → 41/50 correct categories |
| Does classification accuracy imply factual reliability? | Study A: unsupported claims flagged in 8/14 sampled outputs in each arm |
| Can the revised training improve appropriate abstention? | Study B: original/v2 4/18 → 18/18 correct abstentions; failure detection 14/18 → 17/18 |
| What are the costs and remaining limitations? | Original adapter latency, residual explanation errors, synthetic/generalization limits |

Data composition, target explanations and selected checkpoints all changed in v2;
the study does not isolate the causal effect of abstention examples alone.
Abstention here means declining an unsupported diagnosis. No calibrated confidence
or risk-coverage curve is claimed. Model improvement is scored on raw outputs;
the application's evidence screen remains a separate safeguard.

Presenter's through-line: “We initially emphasized recognizing failures. We learned
that a diagnostic model must also learn when not to diagnose.”

Slide 5 qualifies factual reliability as an observation from a small review. Slide 8
foregrounds correct abstention alongside retained failure detection on the matched
new test. The original latency benchmark is now slide 11, beside the conclusions.

## Two studies, clearly separated

**Study A:** original v1 synthetic test, 50 records. Base/LoRA scored 25/50 and
41/50. Unsupported-claim flags remained 8/14 per arm in the original same-agent
stratified review. The unmerged adapter was slower in the original benchmark.

**Study B:** new abstention-v2 test, 36 related views of 12 scenarios. Original
LoRA/v2 scored 18/36 and 35/36; correct uncertain abstentions improved from 4/18
to 18/18, and genuine-failure correct counts from 14/18 to 17/18. One v2 reference-ID
error still counts incorrect. Supplementary same-agent baseline review flagged
unsupported factual claims in 7/12 original and 2/12 v2 outputs.

These are different datasets and review samples. Do not present 82% → 97% as one
same-test improvement, or describe either study as independent production proof.
The staging replay is **unscored** and uses structured serving mode, while Study B
scores raw model output without JSON filtering or application overrides.

The current UI defaults to **LoRA v2 · structured JSON · abstention trained**.
Follow [DEMO.md](DEMO.md). The saved replay avoids cluster/GPU timing risk; its
character-bound notification is an observed limitation, not a hidden correction.

## Rebuild and checks

Keep presentation tooling separate from the locked model environment:

```bash
uv run --no-project --python 3.12.13 \
  --with python-pptx==1.0.2 --with matplotlib==3.11.2 --with pillow==13.0.0 \
  python presentation/build.py
```

Run from the checkout root. The builder checks the original evidence and exact
v2 evidence copy against sealed analysis before rendering. It performs no model
inference, training, or cluster operations. Sources are [evidence.json](evidence.json)
and [abstention-v2-evidence.json](abstention-v2-evidence.json).

Build verification checks 12 slides, notes, content bounds, and source hashes.
The overview and key result/demo slides are visually inspected. Native PowerPoint
was not independently rendered by Office/LibreOffice in this environment; the PDF
is rendered from the shared layout specification. SHA256SUMS covers delivered
artifacts; rebuilt PDF/ZIP metadata can differ even with identical content.
