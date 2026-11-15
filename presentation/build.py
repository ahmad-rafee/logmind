"""Build editable PowerPoint, matching PDF/previews and speaker notes from verified evidence.
Run with the isolated versions in build-deps.txt; never modifies the model runtime.
"""

# Long literal slide copy and speaker notes share one evidence source.
# ruff: noqa: E501
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Rectangle
from matplotlib.textpath import TextPath
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent
E = json.loads((ROOT / "evidence.json").read_text())
assert E["status"] == "final_reviewed_and_benchmarked"
BASE, LORA = "zero-shot-v1", "lora-v1"
b, a = E["test"][BASE], E["test"][LORA]
rb, ra = E["review"][BASE], E["review"][LORA]
BG, INK, TEAL, GRAY, RUST = "#F7F5F0", "#152C36", "#008577", "#7B8790", "#BD6848"
W, H = 13.333333, 7.5
(ROOT / "assets").mkdir(exist_ok=True)
(ROOT / "previews").mkdir(exist_ok=True)
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 15,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.labelcolor": INK,
        "text.color": INK,
        "axes.titleweight": "bold",
        "savefig.facecolor": BG,
        "figure.facecolor": BG,
        "pdf.fonttype": 42,
        "svg.fonttype": "none",
        "axes.facecolor": BG,
    }
)


def chart(name, labels, values, colors, title, ylim=None, ylabel=None):
    fig, ax = plt.subplots(figsize=(7.4, 4.1), layout="constrained")
    bars = ax.bar(labels, values, color=colors, width=0.58)
    if ylim:
        ax.set_ylim(*ylim)
    ax.set_title(title, loc="left", fontsize=18, pad=22)
    if ylabel:
        ax.set_ylabel(ylabel)
    ax.grid(axis="y", alpha=0.15)
    ax.set_axisbelow(True)
    for bar, value in zip(bars, values, strict=True):
        ax.annotate(
            f"{value:.0f}%",
            (bar.get_x() + bar.get_width() / 2, value),
            xytext=(0, 7),
            textcoords="offset points",
            ha="center",
            weight="bold",
        )
    path = ROOT / "assets" / f"{name}.png"
    fig.savefig(path, dpi=190)
    fig.savefig(path.with_suffix(".svg"))
    plt.close(fig)
    return str(path)


validation = chart(
    "validation",
    ["Base", "Epoch 1", "Epoch 2", "Epoch 3"],
    [34, 34, 82, 80],
    [GRAY, GRAY, TEAL, GRAY],
    "Validation checkpoint selection",
    (0, 104),
    "Correct / all 50 cases (%)",
)
quality = chart(
    "test",
    ["Base", "LoRA"],
    [b["accuracy"] * 100, a["accuracy"] * 100],
    [GRAY, TEAL],
    "Final test accuracy",
    (0, 108),
    "Correct / all 50 cases (%)",
)
review = chart(
    "review",
    ["Base", "LoRA"],
    [
        100 * rb["unsupported_factual_claims"] / rb["reviewed_predictions"],
        100 * ra["unsupported_factual_claims"] / ra["reviewed_predictions"],
    ],
    [GRAY, TEAL],
    "Sampled unsupported factual claims",
    (0, 105),
    "Reviewed outputs with a claim (%)",
)
fig, axs = plt.subplots(1, 2, figsize=(11.6, 4.1), layout="constrained")
for idx, arm in enumerate((BASE, LORA)):
    warm = E["benchmark"][arm]["warm"]
    color = (GRAY, TEAL)[idx]
    axs[0].bar(idx, warm["median_seconds"], color=color, width=0.5)
    axs[0].scatter(idx, warm["p95_seconds"], color=INK, marker="D", s=50, zorder=3)
    axs[0].annotate(
        f"{warm['median_seconds']:.1f}s",
        (idx, warm["median_seconds"]),
        xytext=(0, 7),
        textcoords="offset points",
        ha="center",
        fontsize=13,
    )
    mem = warm["gpu_peak_allocated_bytes"] / 2**30
    axs[1].bar(idx, mem, color=color, width=0.5)
    axs[1].annotate(
        f"{mem:.2f}",
        (idx, mem),
        xytext=(0, 7),
        textcoords="offset points",
        ha="center",
        fontsize=13,
    )
for ax in axs:
    ax.set_xticks([0, 1], ["Base", "LoRA"])
    ax.grid(axis="y", alpha=0.15)
    ax.set_axisbelow(True)
    ax.set_ylim(bottom=0)
axs[0].set_title("Warm latency: median + p95 diamond", fontsize=16, loc="left")
axs[0].set_ylabel("Seconds")
axs[0].set_ylim(top=max(E["benchmark"][arm]["warm"]["p95_seconds"] for arm in (BASE, LORA)) * 1.3)
axs[1].set_title("Warm peak allocated GPU memory", fontsize=16, loc="left")
axs[1].set_ylabel("GiB")
axs[1].set_ylim(
    top=max(E["benchmark"][arm]["warm"]["gpu_peak_allocated_bytes"] / 2**30 for arm in (BASE, LORA))
    * 1.3
)
perf = ROOT / "assets/performance.png"
fig.savefig(perf, dpi=190)
fig.savefig(perf.with_suffix(".svg"))
plt.close(fig)

slides = []


def slide(section, title, notes):
    e = [
        ("rect", 0, 0, W, H, BG),
        ("rect", 0.48, 0.42, 0.09, 0.37, TEAL),
        ("text", 0.7, 0.39, 11, 0.35, section.upper(), 13, True, TEAL),
        ("text", 0.68, 1.02, 12, 1.12, title, 31, True, INK),
        (
            "text",
            0.7,
            7.12,
            10,
            0.23,
            "LOGMIND  /  Frozen synthetic v1  /  Results frozen 15 Nov 2026",
            10,
            False,
            GRAY,
        ),
        ("text", 12, 7.08, 0.6, 0.3, f"{len(slides) + 1:02d} / 12", 10, False, GRAY),
    ]
    slides.append({"title": title, "elements": e, "notes": notes})
    return e


def txt(e, x, y, w, h, text, size=22, bold=False, color=INK):
    e.append(("text", x, y, w, h, text, size, bold, color))


def box(e, x, y, w, h, value, label):
    e.append(("rect", x, y, w, h, "#E7EEEA"))
    txt(e, x + 0.25, y + 0.22, w - 0.5, 0.75, value, 39, True, TEAL)
    txt(e, x + 0.25, y + 1.05, w - 0.5, h - 1.1, label, 18)


def bullets(e, x, y, w, items, size=22, gap=0.82):
    for i, item in enumerate(items):
        txt(e, x, y + i * gap, w, gap, "• " + item, size)


def image(e, x, y, w, h, path):
    e.append(("image", x, y, w, h, str(path)))


sources = "Sources: experiments/PHASE2_FINAL_REPORT.md; experiments/reports/phase2-final-v1/. "
e = slide(
    "MSGAI research prototype",
    "LogMind: evidence-grounded Kubernetes diagnosis",
    sources
    + "The project is motivated by ZadAlkhier operations, but the evaluation data are synthetic snapshots, not a production validation. The research question is whether a small local instruction model can produce useful, evidence-linked diagnoses, and how prompting, adaptation, factual reliability and inference cost interact. We will distinguish validation used for selection from final confirmation. The final test has prior visibility from earlier phases; it is not a newly blinded holdout. Suggested opening: start with the operational need, then make the measured scope explicit. Timing: 45 seconds.",
)
txt(
    e,
    0.75,
    2.48,
    11.9,
    1.3,
    "A local model, strict JSON outputs,\nand an auditable evaluation path.",
    29,
)
box(e, 0.75, 4.2, 3.6, 2.05, "50", "final test snapshots")
box(e, 4.63, 4.2, 3.6, 2.05, f"{100 * a['accuracy']:.0f}%", "LoRA final accuracy")
box(e, 8.52, 4.2, 3.6, 2.05, "8 GB", "class of GPU used")

e = slide(
    "Problem",
    "Diagnose the supported cause from a supplied snapshot",
    "Source: README.md, DATA_AND_EVALUATION.md and scenario templates. Kubernetes symptoms can have different underlying causes: exit 137 alone does not prove OOM, readiness failure is different from a liveness-triggered shutdown, and an old attempt must not explain the current failure. The system receives only supplied observations. It produces a structured diagnosis and read-only checks; it does not execute remediation. The main failure risks are unsupported deeper causes, mixed attempts and confident answers when evidence is incomplete. Motivation comes from operations, while the measured corpus remains deliberately synthetic. Timing: 45 seconds.",
)
bullets(
    e,
    0.8,
    2.45,
    7.5,
    [
        "Separate primary causes from downstream symptoms.",
        "Preserve container, attempt and timeline identity.",
        "Abstain when diagnostics or a single target are missing.",
        "Recommend read-only inspection checks.",
    ],
    gap=0.88,
)
box(e, 9, 2.6, 3.1, 2.45, "7", "six cause classes\n+ insufficient evidence")

e = slide(
    "Method",
    "An explicit boundary between evidence and evaluation",
    "Sources: CODE_FLOW.md; src/logmind/prompts.py, schemas.py and evaluation.py. Only PromptInput fields enter the prompt: incident ID and supplied observations. Gold category, root cause, scenario identity and expected actions remain outside model input. During supervised training, gold is the answer to learn, not part of the system/user prefix. Raw model text is retained and reparsed. JSON syntax, exact schema and evidence references are separate checks; invalid outputs count incorrect in the full denominator. Factual review then checks whether cited observations actually support the prose. Timing: 55 seconds.",
)
for i, (label, detail) in enumerate(
    [
        ("Snapshot", "status / events / logs"),
        ("PromptInput", "explicit allowlist"),
        ("Local model", "base or LoRA"),
        ("Strict JSON", "syntax + references"),
    ]
):
    x = 0.75 + i * 3.1
    e.append(("rect", x, 2.6, 2.77, 1.58, "#E7EEEA"))
    txt(e, x + 0.15, 2.85, 2.48, 0.48, label, 23, True)
    txt(e, x + 0.15, 3.43, 2.5, 0.6, detail, 16)
    if i < 3:
        txt(e, x + 2.83, 3.04, 0.28, 0.4, "›", 25, True, TEAL)
txt(
    e,
    0.85,
    4.85,
    11.8,
    1.1,
    "Full-denominator scoring + factual review + repeated runtime measurements",
    25,
    True,
)

e = slide(
    "Data",
    "150 synthetic incidents; scenario-isolated splits",
    "Sources: DATA_AND_EVALUATION.md and data/frozen/v1/manifest.json. There are 42 scenario templates and 150 seeded synthetic records. Each split contains 50 records and 14 distinct scenarios. The six answerable classes have related baseline, wording, noisy and long variants; ambiguity cases add missing-diagnostic and target-selection challenges where supported. These variants are correlated, so 50 records are not 50 independent production incidents. The final test was already visible during prior phases, and validation does not contain every ambiguity group. No real production-data generalization claim follows. Timing: 55 seconds.",
)
for x, value, label in [
    (0.75, "50", "train / 14 scenarios"),
    (4.63, "50", "validation / 14 scenarios"),
    (8.52, "50", "test / 14 scenarios"),
]:
    box(e, x, 2.45, 3.6, 2, value, label)
bullets(
    e,
    0.85,
    4.9,
    11.5,
    [
        "Crash, OOM, image pull, probes, missing config, scheduling.",
        "Seeded wording/noise/long variants; strict JSONL contracts.",
    ],
    size=21,
    gap=0.75,
)
txt(
    e,
    0.85,
    6.35,
    11.6,
    0.4,
    "Limits: correlated variants, synthetic coverage, previously visible test.",
    18,
    True,
    RUST,
)

e = slide(
    "Phase 0",
    "Strong rules; a local-model baseline with room to improve",
    "Source: experiments/PHASE0_REPORT.md. Historical Phase 0 test accuracy was 100% for the authored rules and 50% for Qwen3-1.7B. The rules exploit explicit diagnostic facts in this small synthetic corpus; their ceiling is not evidence of universal Kubernetes diagnosis. Their result remains an important comparator, rather than a baseline to hide. The model baseline showed that strict output checks and factual review were needed. Historical results are separated from the freshly measured final base control and from matched runtime comparisons. Timing: 45 seconds.",
)
box(e, 0.8, 2.5, 5.6, 2.2, "100%", "rules on this authored synthetic test")
box(e, 6.75, 2.5, 5.6, 2.2, "50%", "historical Qwen3-1.7B test accuracy")
txt(
    e,
    0.9,
    5.25,
    11.4,
    1,
    "A useful research baseline, with a limited claim about production coverage.",
    24,
    True,
)

e = slide(
    "Phase 1",
    "Input reduction did not improve final diagnosis accuracy",
    "Source: experiments/PHASE1_REPORT.md. Context-v2 retained every original gold excerpt and removed only allowlisted supplied documentation/display notes. The selected candidate saved 34.75% of input tokens on test, but accuracy was 46% versus 50% for full original input. Median latency was similar and the candidate tail was worse. This is an important negative finding: evidence retention and smaller inputs are not sufficient to establish better diagnosis, factual support or speed. The LoRA experiment therefore kept full original inputs and isolated adaptation. Timing: 50 seconds.",
)
box(e, 0.8, 2.5, 3.6, 2.25, "34.75%", "fewer input tokens")
box(e, 4.65, 2.5, 3.6, 2.25, "174/174", "original gold excerpts retained")
box(e, 8.5, 2.5, 3.6, 2.25, "50 → 46%", "reference → selected accuracy")
txt(e, 0.9, 5.3, 11.7, 0.9, "The adaptation experiment kept full original inputs.", 25, True, RUST)

e = slide(
    "Phase 2 design",
    "One fixed LoRA experiment on the frozen train split",
    "Sources: experiments/PHASE2_TRAINING_PROTOCOL.md, PHASE2_TRAINING_REPORT.md and configs/phase2-lora-v1.json. The base Qwen3-1.7B revision stayed frozen in BF16; 8,716,288 FP32 LoRA parameters trained across attention and MLP projections. Rank was 8, alpha 16 and dropout 0.05. AdamW learning rate was 2e-4, batch one with accumulation four and actual-size scaling for the two-row tail. Three epochs produced 39 updates and 150 visits. The assistant-answer-plus-EOS objective masked prompt loss, with no truncation, quantization or prompt/context changes. Training used only train scenarios. Timing: 55 seconds.",
)
bullets(
    e,
    0.85,
    2.35,
    7.2,
    [
        "Frozen BF16 base; 8.72M FP32 adapter parameters.",
        "Rank 8 / alpha 16 / dropout 0.05.",
        "Three epochs, 39 updates, seed 42.",
        "Full original JSON; greedy 512-token decoding.",
    ],
    size=22,
    gap=0.85,
)
box(e, 8.75, 2.55, 3.35, 2.4, "4.84 GiB", "observed training peak\nallocated GPU memory")

txt(e, 0.85, 6.0, 7.4, 0.5, "W' = W + (alpha/r) BA", 25, True, TEAL)
txt(e, 0.85, 6.5, 7.4, 0.35, "Train low-rank A and B; keep W frozen.", 17)

e = slide(
    "Selection",
    "Choose on validation; lock the adapter before test",
    "Source: experiments/PHASE2_TRAINING_REPORT.md and the scientific/final locks. All 50 validation cases were scored for the fresh base and every epoch. Correct counts were 17, 17, 41 and 40; validity was 36, 25, 47 and 47. Epoch two won on the preregistered primary correct-count rule. The valid-output and earliest-epoch tie rules were not needed. We did not stop after a promising checkpoint, change the decoding cap, retrain after test or select by prose quality. The selected checkpoint inventory and complete execution source were hashed before new test generation. Timing: 55 seconds.",
)
image(e, 0.75, 2.15, 7.55, 4.2, validation)
box(e, 8.65, 2.5, 3.45, 2, "Epoch 2", "41/50 correct; 47/50 valid")
txt(e, 8.7, 5.0, 3.45, 1.2, "Primary rule:\naccuracy → validity → earliest epoch", 19, True)

e = slide(
    "Final confirmation",
    "Measure the selected adapter once on all 50 test cases",
    sources
    + f"The fresh base scored {b['correct']}/50 and the locked epoch-two adapter scored {a['correct']}/50. Invalid outputs remain incorrect. The six-class macro-F1 values are {b['macro_f1_six_classes']:.4f} and {a['macro_f1_six_classes']:.4f}; validity is {b['valid_outputs']}/50 and {a['valid_outputs']}/50. This is confirmation on the same previously visible synthetic test set, not a new blinded holdout. Show per-scenario regressions and ambiguity supports in the report rather than hiding them behind aggregate accuracy. Factual support is evaluated separately on the next slide. Timing: 60 seconds.",
)
image(e, 0.75, 2.15, 7.55, 4.2, quality)
box(e, 8.65, 2.5, 3.45, 2, f"{a['valid_outputs']}/50", "LoRA valid outputs")
txt(
    e,
    8.75,
    4.95,
    3.4,
    1.15,
    f"Macro-F1\n{b['macro_f1_six_classes']:.3f} → {a['macro_f1_six_classes']:.3f}",
    24,
    True,
)
txt(
    e,
    0.85,
    6.55,
    11.4,
    0.35,
    "Previously visible synthetic test; no test-based retuning.",
    17,
    True,
    RUST,
)

e = slide(
    "Factual support",
    "Correct labels and supported explanations are separate",
    sources
    + f"The preregistered outcome-stratified review covers {rb['reviewed_predictions']} base and {ra['reviewed_predictions']} adapter outputs, including invalid and ambiguous cases. Unsupported factual-claim flags are {rb['unsupported_factual_claims']}/{rb['reviewed_predictions']} versus {ra['unsupported_factual_claims']}/{ra['reviewed_predictions']}. These are unweighted sample rates from a single agent, not independent human review or unbiased population hallucination estimates. Existing evidence IDs do not prove support. Review checks deeper causes, selected attempts, resource names and read-only recommendation safety. Any reused reference judgments are disclosed in the report after exact input/output equality checks. Timing: 60 seconds.",
)
image(e, 0.75, 2.15, 7.55, 4.2, review)
box(
    e,
    8.65,
    2.5,
    3.45,
    2,
    f"{ra['unsupported_factual_claims']}/{ra['reviewed_predictions']}",
    "LoRA sampled outputs\nwith an unsupported claim",
)
txt(
    e,
    8.7,
    5.0,
    3.5,
    1.1,
    "Single agent.\nStratified sample.\nNot a population rate.",
    18,
    True,
    RUST,
)

e = slide(
    "Runtime and memory",
    "Report measured cost alongside diagnosis quality",
    sources
    + "The benchmark uses eight previously fixed test cases, including a long-context case, with three repetitions per case/arm/mode: 96 measurements. Cold timing includes fresh imports, checks, model/adapter loading and prediction. Warm timing excludes loading and one discarded train warmup per arm. The p95 diamond is a tail percentile, not a confidence interval. Warm arms ran in separate base-then-adapter blocks because only one independent model fits comfortably; order, temperature, host and cache effects remain confounds. Cold arm order alternated. No optimizer was retained. Report output lengths and cold scopes separately. Timing: 65 seconds.",
)
image(e, 0.75, 2.25, 11.8, 4.15, perf)
txt(
    e,
    0.85,
    6.58,
    11.7,
    0.35,
    "24 observations per arm/mode. Warm blocked order; no guaranteed causal speedup.",
    16,
    True,
    RUST,
)

e = slide(
    "Findings and next experiments",
    "A reproducible result with explicit limits",
    sources
    + f"The measured final test accuracy was {100 * b['accuracy']:.0f}% for base and {100 * a['accuracy']:.0f}% for LoRA. The project contributes reproducible scenario-isolated data, strict output/evidence checks, a controlled adaptation comparison, factual review and measured runtime/memory. Context reduction gave a negative accuracy result despite token savings. Keep the limitations central: small synthetic correlated data, prior test visibility, single-agent review and warm-order confounding. Next experiments should broaden independent controlled-cluster snapshots and evaluate quantization separately before combining changes. Phase three has not been run. Timing: 55 seconds, then questions.",
)
bullets(
    e,
    0.85,
    2.35,
    11.6,
    [
        f"Final test accuracy: {100 * b['accuracy']:.0f}% base → {100 * a['accuracy']:.0f}% LoRA.",
        f"Unsupported claims: {rb['unsupported_factual_claims']}/14 → {ra['unsupported_factual_claims']}/14; observed warm latency increased.",
        "Limits: synthetic correlation, prior visibility, single-agent review.",
        "Next: independent scenarios and separate quantization experiments.",
    ],
    size=23,
    gap=0.95,
)
txt(
    e,
    0.9,
    6.45,
    11.2,
    0.4,
    "All claims trace to versioned reports, raw outputs and checksums.",
    18,
    True,
    TEAL,
)


slides[6]["notes"] += (
    " For an adapted linear weight, the update is (alpha/r) BA: A and B are low-rank "
    "trainable matrices while W stays frozen. The tested inference path keeps the "
    "adapter unmerged. Method reference: Hu et al., LoRA (2021), arXiv:2106.09685."
)
slides[9]["notes"] += (
    " Concrete example: the missing_config label is correct, but the root cause says "
    "renderer-settings is absent in demo-shared when the inventory says it exists there; "
    "the missing object is in demo-app. Another output assigns historical attempt-1 OOM "
    "to current attempt 3. These explain why category accuracy and factual support differ."
)
slides[10]["notes"] += (
    f" Cold median/p95: base {E['benchmark'][BASE]['cold']['median_seconds']:.2f}/"
    f"{E['benchmark'][BASE]['cold']['p95_seconds']:.2f} seconds, adapter "
    f"{E['benchmark'][LORA]['cold']['median_seconds']:.2f}/"
    f"{E['benchmark'][LORA]['cold']['p95_seconds']:.2f} seconds. "
    "Warm peaks are isolated inference allocations, not training reservations."
)


def wrapped(value, width, size, bold):
    prop = FontProperties(family="DejaVu Sans", size=size, weight="bold" if bold else "normal")
    lines = []
    for paragraph in value.split("\n"):
        current = ""
        for word in paragraph.split():
            trial = (current + " " + word).strip()
            if (
                current
                and TextPath((0, 0), trial, prop=prop).get_extents().width / 72 > width * 0.96
            ):
                lines.append(current)
                current = word
            else:
                current = trial
        lines.append(current)
    return "\n".join(lines)


for item in slides:
    adjusted = []
    for el in item["elements"]:
        if el[0] == "text":
            kind, x, y, w, h, value, size, bold, color = el
            value = wrapped(value, w, size, bold)
            assert len(value.split("\n")) * size / 72 * 1.15 <= h + 0.12, (item["title"], value, h)
            el = (kind, x, y, w, h, value, size, bold, color)
        adjusted.append(el)
    item["elements"] = adjusted

assert len(slides) == 12
prs = Presentation()
prs.slide_width = Inches(W)
prs.slide_height = Inches(H)
prs.core_properties.title = "LogMind — Phase 2 results"
prs.core_properties.subject = "Frozen evidence-grounded Kubernetes diagnosis experiment"


def draw_element(ax, element):
    kind, x, y, w, h, *data = element
    if kind == "rect":
        ax.add_patch(Rectangle((x, y), w, h, color=data[0], linewidth=0))
    elif kind == "text":
        value, size, bold, color = data
        ax.text(
            x,
            y,
            value,
            fontsize=size,
            fontweight="bold" if bold else "normal",
            color=color,
            va="top",
            linespacing=1.15,
        )
    elif kind == "image":
        ax.imshow(Image.open(data[0]), extent=(x, x + w, y + h, y), aspect="auto", zorder=2)


with PdfPages(ROOT / "logmind-phase2.pdf") as pdf:
    for index, item in enumerate(slides, 1):
        native = prs.slides.add_slide(prs.slide_layouts[6])
        fig = plt.figure(figsize=(W, H))
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(0, W)
        ax.set_ylim(H, 0)
        ax.axis("off")
        for element in item["elements"]:
            kind, x, y, w, h, *data = element
            assert x >= 0 and y >= 0 and x + w <= W + 0.01 and y + h <= H + 0.01
            draw_element(ax, element)
            if kind == "rect":
                shape = native.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(h))
                shape.fill.solid()
                shape.fill.fore_color.rgb = RGBColor.from_string(data[0][1:])
                shape.line.fill.background()
            elif kind == "image":
                native.shapes.add_picture(
                    data[0], Inches(x), Inches(y), width=Inches(w), height=Inches(h)
                )
            else:
                value, size, bold, color = data
                boxshape = native.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
                tf = boxshape.text_frame
                tf.word_wrap = True
                tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
                for n, line in enumerate(value.split("\n")):
                    para = tf.paragraphs[0] if n == 0 else tf.add_paragraph()
                    para.text = line
                    para.font.name = "Arial"
                    para.font.size = Pt(size)
                    para.font.bold = bold
                    para.font.color.rgb = RGBColor.from_string(color[1:])
                    para.space_after = Pt(0)
                    para.line_spacing = 1.15
        native.notes_slide.notes_text_frame.text = item["notes"]
        pdf.savefig(fig)
        fig.savefig(ROOT / "previews" / f"{index:02d}.png", dpi=100)
        plt.close(fig)
prs.save(ROOT / "logmind-phase2.pptx")
(ROOT / "speaker-notes.md").write_text(
    "# LogMind — 12-slide speaker notes\n\nTarget length: approximately 10–12 minutes, plus questions.\n\n"
    + "".join(f"## {i}. {s['title']}\n\n{s['notes']}\n\n" for i, s in enumerate(slides, 1))
)
thumbs = []
for p in sorted((ROOT / "previews").glob("*.png")):
    im = Image.open(p).convert("RGB")
    im.thumbnail((533, 300))
    thumbs.append(im.copy())
contact = Image.new("RGB", (533 * 3, 300 * 4), "#DFE4DF")
for i, im in enumerate(thumbs):
    contact.paste(im, ((i % 3) * 533, (i // 3) * 300))
contact.save(ROOT / "overview.png")
check = Presentation(ROOT / "logmind-phase2.pptx")
assert len(check.slides) == 12 and all(
    len(s.notes_slide.notes_text_frame.text) > 100 for s in check.slides
)
(ROOT / "build-verification.json").write_text(
    json.dumps(
        {
            "slides": 12,
            "speaker_notes_on_every_slide": True,
            "shape_bounds_checked": True,
            "source": "evidence.json",
            "pdf_and_preview_renderer": "same content/geometry as native PowerPoint; charts rasterized, slide text editable in PPTX",
        },
        indent=2,
    )
    + "\n"
)
print("Built 12-slide PPTX, PDF, previews and speaker notes")
