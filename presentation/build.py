"""Build editable PowerPoint, matching PDF/previews and speaker notes from verified evidence.
Run with the isolated versions in build-deps.txt; never modifies the model runtime.
"""

# Long literal slide copy and speaker notes share one evidence source.
# ruff: noqa: E501
import hashlib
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
V2_BYTES = (ROOT / "abstention-v2-evidence.json").read_bytes()
assert (
    V2_BYTES == (ROOT.parent / "experiments/reports/abstention-lora-v2/analysis.json").read_bytes()
)
V = json.loads(V2_BYTES)
assert V["behavioral_improvement_criterion_met"] is True
assert E["test"]["zero-shot-v1"]["n"] == 50 and V["test"]["new-lora"]["n"] == 36
BASE, LORA = "zero-shot-v1", "lora-v1"
b, a = E["test"][BASE], E["test"][LORA]
rb, ra = E["review"][BASE], E["review"][LORA]
# Slide copy intentionally names these sealed outcomes; fail if evidence is swapped.
assert [b["correct"], a["correct"], b["valid_outputs"], a["valid_outputs"]] == [25, 41, 45, 44]
assert [rb["unsupported_factual_claims"], ra["unsupported_factual_claims"]] == [8, 8]
assert [V["test"][arm]["category_correct"] for arm in ("base", "old-lora", "new-lora")] == [
    14,
    18,
    35,
]
assert [
    V["test"]["new-lora"][k]
    for k in ("failure_correct", "abstention_correct", "valid", "normal_false_failure_claims")
] == [17, 18, 35, 0]
assert [
    V["test"]["old-lora"][k]
    for k in ("failure_correct", "abstention_correct", "normal_false_failure_claims")
] == [14, 4, 6]
assert [
    V["supplementary_review"]["summaries"][arm]["unsupported_factual_claims"]
    for arm in ("base", "old-lora", "new-lora")
] == [9, 7, 2]
BG, INK, TEAL, GRAY, RUST = "#F7F5F0", "#152C36", "#008577", "#7B8790", "#BD6848"
W, H = 13.333333, 7.5
(ROOT / "assets").mkdir(exist_ok=True)
(ROOT / "previews").mkdir(exist_ok=True)
plt.rcParams.update(
    {
        "font.family": "Liberation Sans",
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


def chart(name, labels, values, colors, title, ylim=None, ylabel=None, denominator=None):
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
            f"{value:.0f}/{denominator}" if denominator else f"{value:.0f}%",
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


quality = chart(
    "original-test",
    ["Base", "Original LoRA"],
    [b["correct"], a["correct"]],
    [GRAY, TEAL],
    "Study A · original v1 test",
    (0, 57),
    "Correct categories",
    50,
)
v2quality = chart(
    "abstention-test",
    ["Base", "Original LoRA", "LoRA v2"],
    [V["test"][arm]["category_correct"] for arm in ("base", "old-lora", "new-lora")],
    [GRAY, RUST, TEAL],
    "Study B · new v2 test",
    (0, 42),
    "Correct categories",
    36,
)
v2review = chart(
    "abstention-review",
    ["Base", "Original LoRA", "LoRA v2"],
    [
        V["supplementary_review"]["summaries"][arm]["unsupported_factual_claims"]
        for arm in ("base", "old-lora", "new-lora")
    ],
    [GRAY, RUST, TEAL],
    "Study B · unsupported factual claims",
    (0, 14),
    "Flagged baseline outputs",
    12,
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


def slide(section, title, notes, footer="LOGMIND / MSGAI / Evidence through 16 Nov 2026"):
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
            footer,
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


sources_a = (
    "Study A sources: experiments/PHASE2_FINAL_REPORT.md and experiments/reports/phase2-final-v1/. "
)
sources_b = "Study B sources: experiments/ABSTENTION_V2_REPORT.md and experiments/reports/abstention-lora-v2/analysis.json. "
scope_a = "STUDY A / Original v1 test: 50 synthetic records / Previously visible"
scope_b = "STUDY B / New v2 test: 36 related views of 12 scenarios / Raw model outputs"

e = slide(
    "Act I / The research question",
    "LogMind: Teaching Small Language Models When Not to Diagnose",
    "Opening, 30 seconds. State the central question: can we teach a small language model to diagnose Kubernetes failures without inventing problems when evidence is insufficient? Define abstention as declining an unsupported diagnosis, not a calibrated confidence estimate. LogMind grew from ZadAlkhier operational needs: make a Kubernetes snapshot easier to understand without changing a cluster. The question is whether a small local model can identify a supported cause, cite evidence, and decline a diagnosis when the snapshot does not establish one. Begin with the real showcase failure on slide 2, then use two distinct experiments to investigate adaptation, factual reliability, abstention, and cost. The presentation is thematic rather than a claim that the staging example preceded Study A. Study A used the original synthetic v1 test. Study B introduced normal-operation and abstention examples. Their scores must not be treated as one continuous leaderboard. Sources: both results reports and docs/WEB_UI.md.",
)
txt(
    e,
    0.8,
    2.48,
    11.7,
    1.05,
    "Can a small language model diagnose Kubernetes failures\nwithout inventing problems when evidence is insufficient?",
    29,
)
box(e, 0.8, 4.25, 3.65, 1.9, "Observe", "selected container + attempt")
box(e, 4.8, 4.25, 3.65, 1.9, "Diagnose", "cite the supplied evidence")
box(e, 8.8, 4.25, 3.65, 1.9, "Abstain", "when no cause is established")

e = slide(
    "Act I / A diagnostic failure / Unscored",
    "The container looked healthy. The model diagnosed a crash.",
    "45 seconds. This motivating example was observed after the original study; it appears early here to establish the research problem. A running and ready snapshot does not prove end-to-end health, but it supplied no support for the claimed crash. After the original study, the local UI was connected to an authorized staging cluster through explicit read-only collection. The selected container was Running and ready, restart count zero, with successful startup logs. The original LoRA still asserted a container crash, even with a valid structured response and real citation IDs. That is a factual and target-evidence failure, not just malformed JSON. The example here is sanitized and shortened; no production logs or identifiers are embedded in the deck. The replay is unscored and separate from both synthetic studies. Source: docs/WEB_UI.md and local saved run a3061821-aba3-49ff-b380-f70884ad58b2.",
    "SHOWCASE / Sanitized illustration of an observed snapshot / Unscored",
)
e.append(("rect", 0.8, 2.45, 5.7, 3.55, "#E7EEEA"))
e.append(("rect", 6.85, 2.45, 5.65, 3.55, "#F4E8DF"))
txt(e, 1.05, 2.72, 5.2, 0.5, "Supplied evidence", 24, True, TEAL)
bullets(
    e,
    1.05,
    3.55,
    5.1,
    ["State: Running; ready: true", "Restart count: 0", "Logs: successful startup"],
    22,
    0.62,
)
txt(e, 7.12, 2.72, 5.05, 0.5, "Original model proposal", 24, True, RUST)
txt(e, 7.12, 3.55, 5.05, 0.55, "container_crash", 28, True, RUST)
txt(e, 7.12, 4.35, 5.05, 1, "The container exited\nwithout restarting.", 24)
txt(
    e,
    0.95,
    6.38,
    11.4,
    0.45,
    "An existing citation can still be used incorrectly. JSON validity is not truth.",
    21,
    True,
)

e = slide(
    "Act I / Evidence and system boundary",
    "From Kubernetes evidence to a diagnosis",
    "50 seconds. Collection and diagnosis are separate. A user selects a namespace, pod and regular container, previews the read-only snapshot, and submits only incident ID and observations. Status, events and optional logs retain observation IDs. Gold labels and scenario identities stay outside the prompt. Qwen3-1.7B or a LoRA adapter generates a proposal. JSON/schema/reference checks establish structural validity; the application evidence screen tests minimum category signals. Neither verifies every sentence. A reviewer compares the answer with the input. Recommended checks are informational and are never executed. Sources: schemas.py, prompts.py, web/worker.py, web/evidence_check.py, docs/WEB_UI.md.",
)
for i, (label, detail) in enumerate(
    [
        ("Snapshot", "status / events / logs"),
        ("Local model", "Qwen3-1.7B + LoRA"),
        ("Validate", "JSON + references"),
        ("Evidence check", "support or reject"),
    ]
):
    x = 0.8 + i * 3.1
    e.append(("rect", x, 2.5, 2.8, 1.65, "#E7EEEA"))
    txt(e, x + 0.16, 2.78, 2.5, 0.42, label, 21, True)
    txt(e, x + 0.16, 3.39, 2.5, 0.55, detail, 16)
    if i < 3:
        txt(e, x + 2.83, 3.06, 0.25, 0.4, "›", 25, True, TEAL)
txt(e, 0.9, 4.78, 11.5, 0.65, "The reviewer sees the proposal and its original evidence.", 25, True)
txt(
    e,
    0.9,
    5.75,
    11.5,
    0.65,
    "Gold labels stay outside the prompt. Cluster changes stay outside the system.",
    21,
)

e = slide(
    "Act II / Study A / Experimental design",
    "Can a small model recognize Kubernetes failures?",
    "50 seconds. Original v1 contains 150 synthetic records from 42 authored scenarios: 50 records and 14 scenarios in each split. Variants of a scenario stay together, but families and diagnostic signatures are related. The deterministic rules achieved 100% on this small authored test; the local base model achieved 50%. Keep that strong rules comparator visible without claiming universal coverage. Phase 1 context reduction saved 34.75% of input tokens and retained supplied gold excerpts, but test accuracy fell from 50% to 46%. Smaller inputs did not establish better diagnosis. Source: data/frozen/v1/manifest.json, PHASE0_REPORT.md, PHASE1_REPORT.md.",
    scope_a,
)
box(e, 0.8, 2.4, 3.65, 1.95, "50 / 50 / 50", "train / validation / test")
box(e, 4.8, 2.4, 3.65, 1.95, "100%", "rules on the authored v1 test")
box(e, 8.8, 2.4, 3.65, 1.95, "50%", "Qwen base on the v1 test")
bullets(
    e,
    0.9,
    4.9,
    11.4,
    [
        "Six causes: crash, OOM, image pull, probes, missing config, scheduling.",
        "Context reduction saved tokens, but accuracy fell: 50% → 46%.",
    ],
    21,
    0.78,
)
txt(
    e,
    0.9,
    6.55,
    11.4,
    0.3,
    "Related variants; prior test visibility; no production-validation claim.",
    17,
    True,
    RUST,
)

e = slide(
    "Act II / RQ1: adaptation / RQ2: factual reliability",
    "LoRA improved classification accuracy, but not observed factual reliability.",
    sources_a
    + "65 seconds. The factual-reliability finding is limited to the observed 14-output same-agent sample in each arm; do not infer a general absence of improvement. The original selected epoch-2 adapter scored 41/50 categories versus the fresh base's 25/50. All invalid outputs remain incorrect. LoRA trains low-rank A and B while the base W stays frozen: W' = W + (alpha/r)BA. This run used rank 8, alpha 16, dropout .05, a BF16 base and FP32 adapters. The 8.72M adapter parameters trained for a three-epoch budget, and epoch two won on validation before final confirmation. Validity actually fell from 45/50 to 44/50. Both arms missed both ambiguity abstentions. A same-agent, stratified 14-output review flagged unsupported factual claims in 8/14 for each arm. This is not a population hallucination rate.",
    scope_a,
)
image(e, 0.65, 2.22, 7.4, 4.1, quality)
box(e, 8.55, 2.52, 3.7, 1.9, "8/14 → 8/14", "sampled unsupported claims")
txt(
    e,
    8.7,
    4.73,
    3.65,
    1.15,
    "Validity: 45/50 → 44/50\nAmbiguity: 0/2 in both arms\n14 sampled outputs; same-agent review",
    18,
)
txt(
    e,
    0.9,
    6.48,
    11.4,
    0.4,
    "Frozen W + low-rank update (α/r)BA · rank 8 · 8.72M trained parameters",
    18,
    True,
    TEAL,
)

e = slide(
    "Act III / The objective: supported selective diagnosis",
    "Diagnose when supported; abstain otherwise",
    "55 seconds. The revised objective is supported selective diagnosis: identify failures when evidence supports them, and abstain otherwise. We did not measure a calibrated risk-coverage curve. First, constrained decoding prevents many malformed JSON and invented-ID outputs; it does not decide whether a crash is supported. Second, a conservative application screen checks the selected target and attempt, minimum category signals and conflicting current state. It rejects unsupported proposals while keeping the model's raw answer unchanged. This is application protection, not a repaired model prediction or a full factual verifier. Third, a new dataset and fresh adapter teach normal-operation, recovered and ambiguous snapshots. The primary v2 research scores use raw decoding, so the application screen cannot conceal model errors. Sources: web/structured.py, web/evidence_check.py, abstention_data.py, ABSTENTION_V2_TRAINING_PROTOCOL.md.",
)
for y, number, title, detail in [
    (2.35, "01", "Constrain the format", "Valid JSON and supplied IDs; no factual guarantee."),
    (
        3.72,
        "02",
        "Screen evidence",
        "Reject unsupported proposals; preserve the raw model answer.",
    ),
    (
        5.09,
        "03",
        "Teach abstention",
        "Add normal, recovered, unrelated-target and incomplete snapshots.",
    ),
]:
    e.append(("rect", 0.8, y, 11.7, 1.15, "#E7EEEA"))
    txt(e, 1.02, y + 0.24, 0.7, 0.5, number, 27, True, TEAL)
    txt(e, 1.95, y + 0.2, 4.05, 0.45, title, 23, True)
    txt(e, 6.25, y + 0.23, 5.9, 0.75, detail, 19)

e = slide(
    "Act III / RQ3: teaching abstention / Study B design",
    "Training v2: normal, recovered, and ambiguous cases",
    sources_b
    + "65 seconds. V2 has 50 train examples, of which 20 are abstentions, versus two of 50 in v1. Training replays only the 14 original train baselines; v1 validation and test never enter gradients. The new validation and test splits each have 36 related views from 12 scenarios. There are six genuine-failure categories and six abstention families. Use a fresh rank-8 adapter on the same pinned base, with the same three-epoch, 39-update budget. Data composition and shorter target explanations both changed; selected epochs differ too. After every epoch, score all validation views. Select by the minimum of correct failures and correct uncertain abstentions, then total correct, validity and earlier epoch. This prevents selecting by abstention alone. Epoch three won before test. Shared templates and same-author gold visibility limit the claim.",
    "STUDY B / Separate data and target format / No test-based tuning",
)
box(e, 0.8, 2.35, 3.65, 1.95, "20 / 50", "train examples teach abstention")
box(e, 4.8, 2.35, 3.65, 1.95, "36 / 36", "validation / test views")
box(e, 8.8, 2.35, 3.65, 1.95, "Epoch 3", "chosen on balanced validation")
bullets(
    e,
    0.9,
    4.77,
    11.4,
    [
        "Normal service, completed Job, recovery, unrelated failure, missing evidence, no target.",
        "Fresh LoRA; 39 updates. Select for both failure detection and abstention.",
    ],
    20,
    0.78,
)
txt(
    e,
    0.9,
    6.5,
    11.5,
    0.35,
    "Three views per new scenario; related families across splits; author-reviewed gold.",
    17,
    True,
    RUST,
)

e = slide(
    "Act III / RQ3: abstention and failure detection / Study B",
    "V2 learned when to abstain—without sacrificing failure detection",
    sources_b
    + "70 seconds. Emphasize abstention without a detection tradeoff on this matched synthetic test: 4/18 to 18/18 correct abstentions, with failures improving 14/18 to 17/18. This is an observed result, not a general guarantee of no sacrifice. All three controls used the same raw-model prompt and 512-token budget, with no JSON filter, repair or application override. Category-correct counts were 14/36 for base, 18/36 for original LoRA and 35/36 for v2. Original LoRA detected 14/18 genuine failures and correctly abstained on 4/18; v2 reached 17/18 and 18/18. On the 12 normal/recovered/unrelated-target views, valid failure claims fell from six to zero; old had two invalid outputs, new none in that subset. The one invalid v2 response copied an incident ID incorrectly on a scheduling case and still counts wrong. All 36 v2 responses parsed as JSON. Baseline-only accuracy was 7/12 original versus 12/12 v2. The 36 views are correlated; these are separate data from Study A, not an 82%-to-97% progression on one test set. V2 regression performance on original v1 was not measured.",
    scope_b,
)
image(e, 0.65, 2.22, 7.4, 4.1, v2quality)
for y, label, value in [
    (2.5, "Failure correct /18", "14 → 17"),
    (3.77, "Correct abstentions /18", "4 → 18"),
    (5.04, "Normal-target false claims /12", "6 → 0"),
]:
    txt(e, 8.62, y, 3.8, 0.38, label, 17, True)
    txt(e, 8.62, y + 0.43, 3.8, 0.62, value, 33, True, TEAL)
txt(
    e,
    0.9,
    6.55,
    11.4,
    0.34,
    "36 related synthetic views; shared scenario families. No production-reliability claim.",
    18,
    True,
    RUST,
)

e = slide(
    "Act III / RQ4: remaining factual errors / Study B",
    "Better decisions do not guarantee perfect explanations",
    sources_b
    + "60 seconds. Supplementary same-agent review covered all 12 baseline test outputs per arm, the same input IDs across arms. Unsupported factual claims were flagged in 9/12 base, 7/12 original LoRA, and 2/12 v2 outputs. This post-selection review is not the original 14-case outcome-stratified policy, not independent human review and not a population hallucination rate. Two v2 answers correctly abstained yet denied supplied evidence: a recovered case had restart_count=1 and historical termination, and a completed Job had aligned timestamps and success logs. All 12 v2 recommendation lists were read-only under this review, but this small sample does not certify the system. The application screen verifies minimum category signals, not these entire sentences. Sources include manual-baseline-review.json.",
    "STUDY B / Supplementary review: 12 baseline outputs per arm / Same agent",
)
image(e, 0.65, 2.22, 7.4, 4.1, v2review)
txt(e, 8.55, 2.47, 3.85, 0.55, "Residual v2 errors", 24, True, RUST)
txt(e, 8.55, 3.28, 3.85, 1.12, "Denies a restart\ndespite restart_count=1.", 22)
txt(e, 8.55, 4.72, 3.85, 1.23, "Denies aligned diagnostics\ndespite matching completion logs.", 22)
txt(
    e,
    0.9,
    6.52,
    11.4,
    0.35,
    "12 baseline cases per arm; same-agent review. Explanation errors remain.",
    19,
    True,
    RUST,
)

e = slide(
    "Act IV / 60–75 second showcase / Unscored",
    "Same evidence, different decision: original LoRA vs. v2",
    "75 seconds, including the demo. Open the local workbench at /#incidents and choose the saved v2 replay d98125af-700a-4c5f-aea5-e63940b8c947. Its inputs are byte-identical to the original unsupported crash run a3061821-aba3-49ff-b380-f70884ad58b2. Show the Running/ready status and startup logs, the insufficient_evidence category, uncertain=true, and status/log citations. This time the model abstained; the application did not replace a failure proposal. The UI uses separately configured structured decoding, unlike Study B's raw scoring. A text field hit its 240-character bound and has a fragment; show the generation note rather than claiming a perfect explanation. If collection or GPU is unavailable, use this slide and saved evidence as the fallback. New live collection remains read-only with optional logs and preview. No repair is executed. Sources: docs/WEB_UI.md and presentation/DEMO.md.",
    "SHOWCASE / Saved staging replay / Unscored / Structured serving mode",
)
e.append(("rect", 0.8, 2.4, 11.7, 1.2, "#E7EEEA"))
txt(
    e, 1.05, 2.69, 11.2, 0.55, "Running + ready + zero restarts + successful startup logs", 25, True
)
box(e, 0.8, 4.0, 5.65, 1.95, "Original: crash", "unsupported proposal; retained for inspection")
box(e, 6.85, 4.0, 5.65, 1.95, "V2: abstain", "no failure established; uncertain = true")
txt(
    e,
    0.95,
    6.4,
    11.3,
    0.42,
    "Preview → select v2 → follow citations. Saved replay is the fallback.",
    20,
    True,
)

e = slide(
    "Act IV / Limitations / RQ4: inference cost",
    "Better accuracy came with an inference cost",
    sources_a
    + "45 seconds. After the demo, briefly separate the reliability result from deployment cost. These are the original Study A measurements; v2 speed remains unmeasured. The original benchmark had eight fixed inputs and three repetitions per arm and mode: 24 cold and 24 warm observations per arm. Warm median latency was 10.96 seconds for base and 21.41 for LoRA; p95 was 14.96 versus 46.66 seconds. The diamond is a tail percentile, not a confidence interval. Peak allocated warm GPU memory was approximately 3.83 and 4.02 GiB. Cold order alternated, but warm models ran in separate base-then-adapter blocks under a documented amendment. Host, cache, temperature and output length remain confounds. Do not call this a causal adapter speed comparison, and do not transfer these measurements to v2. Quantization has not been evaluated.",
    scope_a,
)
image(e, 0.75, 2.25, 11.8, 4.05, perf)
txt(
    e,
    0.9,
    6.48,
    11.5,
    0.43,
    "24 observations per arm/mode · Warm blocked order · V2 has no matched speed benchmark",
    16,
    True,
    RUST,
)

e = slide(
    "Act IV / Lessons, limitations, and next work",
    "Toward evidence-grounded small language models",
    "45 seconds. Close the central research question with a bounded answer: this combination of data, targets and selection improved appropriate abstention in our controlled synthetic study; independent generalization is unproven. We initially emphasized recognizing failures, then learned to evaluate when not to diagnose. The original study showed that adaptation can improve labels without improving factual review or speed. The live failure exposed missing normal-operation coverage. V2 improved matched raw-model abstention and failure detection on a new synthetic test, while attributed review still found explanation errors. The contributions are a local read-only workflow, strict auditable records, versioned scenario groups and a reproducible correction cycle. Both studies remain small and synthetic with shared families and same-agent review; Study A also has prior test visibility and benchmark-order confounding. Next priorities are independent operational/controlled-cluster scenarios and human factual review, followed by separate quantization experiments. Phase 3 is not complete. End on a bounded claim: the model should explain what the supplied evidence supports, and decline what it does not.",
)
bullets(
    e,
    0.9,
    2.38,
    11.5,
    [
        "Task accuracy alone does not establish factual reliability.",
        "Train and evaluate both failure detection and appropriate abstention.",
        "Next: independent scenarios and human factual review.",
        "Quantization is future work; speed and reliability must be measured separately.",
    ],
    23,
    0.92,
)
txt(
    e,
    0.95,
    6.43,
    11.3,
    0.45,
    "A diagnostic model must also learn when not to diagnose.",
    21,
    True,
    TEAL,
)


def wrapped(value, width, size, bold):
    prop = FontProperties(family="Liberation Sans", size=size, weight="bold" if bold else "normal")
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


for index, item in enumerate(slides, 1):
    item["elements"] = [
        (*el[:5], f"{index:02d} / 12", *el[6:])
        if el[0] == "text" and el[1] == 12 and el[2] == 7.08
        else el
        for el in item["elements"]
    ]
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
prs.core_properties.title = "LogMind — Teaching Small Language Models When Not to Diagnose"
prs.core_properties.subject = (
    "Original study and separate abstention-v2 experiment; read-only showcase"
)
prs.core_properties.author = "LogMind project"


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


with PdfPages(
    ROOT / "logmind-phase2.pdf",
    metadata={"Title": prs.core_properties.title, "Author": "LogMind project"},
) as pdf:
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
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        text_elements = [el for el in item["elements"] if el[0] == "text"]
        for artist, element in zip(ax.texts, text_elements, strict=True):
            _, x, y, w, h, *_ = element
            bounds = artist.get_window_extent(renderer).transformed(ax.transData.inverted())
            assert bounds.x0 >= x - 0.02 and bounds.x1 <= x + w + 0.02, (
                item["title"],
                artist.get_text(),
                "rendered text width",
            )
            assert bounds.y0 >= y - 0.02 and bounds.y1 <= y + h + 0.12, (
                item["title"],
                artist.get_text(),
                "rendered text height",
            )
        pdf.savefig(fig)
        fig.savefig(ROOT / "previews" / f"{index:02d}.png", dpi=100)
        plt.close(fig)
prs.save(ROOT / "logmind-phase2.pptx")
(ROOT / "speaker-notes.md").write_text(
    "# LogMind — refined 12-slide speaker notes\n\nTarget: approximately 11 minutes including the short demo, plus questions. Studies A and B use different datasets.\n\n"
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
for path in (ROOT / "assets").glob("*.svg"):
    path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")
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
            "rendered_text_bounds_checked": True,
            "sources": ["evidence.json", "abstention-v2-evidence.json"],
            "evidence_sha256": {
                name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                for name in ("evidence.json", "abstention-v2-evidence.json")
            },
            "study_a_test_n": 50,
            "study_b_test_views": 36,
            "study_b_test_scenarios": 12,
            "live_replay_unscored": True,
            "narrative": "Four acts: problem, initial experiment, correction, demonstration and conclusions",
            "central_question": "Can a small language model diagnose Kubernetes failures without inventing problems when evidence is insufficient?",
            "font_metrics": "Liberation Sans for PDF/measurement; metrically compatible Arial in PPTX",
            "pdf_and_preview_renderer": "same content/geometry as native PowerPoint; charts rasterized, slide text editable in PPTX",
        },
        indent=2,
    )
    + "\n"
)
print("Built 12-slide PPTX, PDF, previews and speaker notes")
