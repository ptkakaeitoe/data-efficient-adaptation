"""Draw the Chapter 1-3 figures from the project's real numbers.

Run: uv run --with matplotlib python research/ch1-3/make_figures.py
Writes PNGs to research/ch1-3/figures/.
"""
import json, math
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "figures"; OUT.mkdir(exist_ok=True)
DATA = ROOT / "artifacts/research/datasets/qa-e873f9a0a191"

INK, MUTED, LINE, FILL, BLUE, BLUE_L = "#17181a", "#6b6b6b", "#cfcfcf", "#f1f1ef", "#2659f2", "#dbe4fd"
plt.rcParams.update({
    "font.family": "Arial", "font.size": 9, "text.color": INK, "axes.edgecolor": LINE,
    "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 300,
})
W = 6.3  # inches, fits the 6.26 in text block


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight", pad_inches=0.06, facecolor="white")
    plt.close(fig)


def box(ax, x, y, w, h, title, sub="", fc=FILL, ec=LINE, tc=INK, size=9, sub_size=7.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.012",
                                fc=fc, ec=ec, lw=0.8, mutation_aspect=1))
    if sub:
        ax.text(x + w / 2, y + h * 0.62, title, ha="center", va="center", fontsize=size, weight="bold", color=tc)
        ax.text(x + w / 2, y + h * 0.3, sub, ha="center", va="center", fontsize=sub_size, color=MUTED, linespacing=1.3)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=size, weight="bold", color=tc)


def arrow(ax, x1, y1, x2, y2, c=MUTED):
    ax.annotate("", (x2, y2), (x1, y1), arrowprops=dict(arrowstyle="-|>", color=c, lw=0.9, shrinkA=0, shrinkB=0, mutation_scale=8))


def canvas(h):
    fig = plt.figure(figsize=(W, h))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    return fig, ax


# Figure 1.1 - research framework (classic)
SERIF = {"family": "Times New Roman"}
fig, ax = canvas(2.3)
def kbox(x, y, w, h, title, sub, dashed=False):
    ax.add_patch(plt.Rectangle((x, y), w, h, fc="white", ec=INK, lw=0.8))
    ax.text(x + w / 2, y + h * 0.64, title, ha="center", va="center", fontsize=10, weight="bold", fontdict=SERIF)
    ax.text(x + w / 2, y + h * 0.30, sub, ha="center", va="center", fontsize=8.5, fontdict=SERIF, color="#333333", linespacing=1.3)
def karr(p1, p2):
    ax.annotate("", p2, p1, arrowprops=dict(arrowstyle="-|>", color=INK, lw=0.8, mutation_scale=9, shrinkA=0, shrinkB=0))
kbox(0.00, 0.37, 0.17, 0.26, "Limited data", "original\nexamples")
kbox(0.27, 0.64, 0.25, 0.26, "Repetition", "originals shown\nrepeatedly")
kbox(0.27, 0.10, 0.25, 0.26, "Augmentation", "originals plus\nAI paraphrases")
kbox(0.62, 0.37, 0.17, 0.26, "Fixed budget", "equal training\ntokens")
kbox(0.85, 0.37, 0.15, 0.26, "Compare", "held-out\ntest set")
karr((0.17, 0.53), (0.27, 0.77)); karr((0.17, 0.47), (0.27, 0.23))
karr((0.52, 0.77), (0.62, 0.55)); karr((0.52, 0.23), (0.62, 0.45)); karr((0.79, 0.50), (0.85, 0.50))
save(fig, "fig1_1_core_comparison")

# Figure 2.1 - where the study sits in the literature (classic 2x2 grid)
fig, ax = canvas(2.9)
SERIF = {"family": "Times New Roman"}
x0, xc, x1, x2 = 0.02, 0.19, 0.585, 0.98   # row-label col | pretraining | fine-tuning
y_top, y_head, y_mid, y_bot = 0.96, 0.80, 0.46, 0.08
for y in (y_top, y_bot):
    ax.plot([x0, x2], [y, y], color=INK, lw=1.1)
for y in (y_head,):
    ax.plot([x0, x2], [y, y], color=INK, lw=0.7)
ax.plot([x0, x2], [y_mid, y_mid], color=INK, lw=0.4)
ax.plot([xc, xc], [y_bot, y_top], color=INK, lw=0.4)
ax.plot([x1, x1], [y_bot, y_top], color=INK, lw=0.4)
ax.text((xc + x1) / 2, (y_top + y_head) / 2, "Pretraining", ha="center", va="center", fontsize=11, weight="bold", fontdict=SERIF)
ax.text((x1 + x2) / 2, (y_top + y_head) / 2, "Fine-tuning", ha="center", va="center", fontsize=11, weight="bold", fontdict=SERIF)
ax.text(x0 + 0.01, (y_head + y_mid) / 2, "Repetition", va="center", fontsize=11, weight="bold", fontdict=SERIF)
ax.text(x0 + 0.01, (y_mid + y_bot) / 2, "Augmentation", va="center", fontsize=11, weight="bold", fontdict=SERIF)
cells = [
    ((xc + x1) / 2, (y_head + y_mid) / 2, "Repeating data a few times works\nalmost as well as new data.", "Muennighoff et al. (2023)", False),
    ((xc + x1) / 2, (y_mid + y_bot) / 2, "Rephrased text improves training,\nbut generating it is costly.", "Maini et al. (2024)", False),
    ((x1 + x2) / 2, (y_head + y_mid) / 2, "Rarely tested with a fixed budget.\nThis study uses it as the baseline.", "", True),
    ((x1 + x2) / 2, (y_mid + y_bot) / 2, "Generated questions help on some\ntasks; filters can keep wrong labels.", "Alberti et al. (2019); Samuel et al. (2024);\nZiegler et al. (2025)", False),
]
for x, y, text, cite, me in cells:
    ax.text(x, y + (0.03 if cite else 0), text, ha="center", va="center", fontsize=10, linespacing=1.45,
            weight="bold" if me else "normal", fontdict=SERIF)
    if cite:
        ax.text(x, y - 0.075 - 0.02 * cite.count("\n"), cite, ha="center", va="center", fontsize=8, style="italic", color="#555555", fontdict=SERIF, linespacing=1.3)
save(fig, "fig2_1_literature_map")

# Figure 3.1 - experiment workflow (classic, no counts)
fig, ax = canvas(4.0)
SERIF = {"family": "Times New Roman"}
BH = 0.11
X3, W3 = [0.14, 0.43, 0.72], 0.26


def cbox(x, y, title, sub, w=W3):
    ax.add_patch(plt.Rectangle((x, y), w, BH, fc="white", ec=INK, lw=0.8))
    ax.text(x + w / 2, y + BH * 0.65, title, ha="center", va="center", fontsize=10, weight="bold", fontdict=SERIF)
    ax.text(x + w / 2, y + BH * 0.30, sub, ha="center", va="center", fontsize=8.5, fontdict=SERIF, color="#333333")


def arr(p1, p2):
    ax.annotate("", p2, p1, arrowprops=dict(arrowstyle="-|>", color=INK, lw=0.8, mutation_scale=9, shrinkA=0, shrinkB=0))


A, B, Cc, D = 0.82, 0.57, 0.37, 0.08
for y in (0.75, 0.29):
    ax.plot([0.0, 0.98], [y, y], color=LINE, lw=0.8, ls=(0, (1, 2)))
for y, t in ((A + BH / 2, "Data"), ((B + Cc + BH) / 2, "Training"), (D + BH / 2, "Evaluation")):
    ax.text(0.04, y, t, rotation=90, ha="center", va="center", fontsize=10.5, style="italic", fontdict=SERIF)
rowA = [("Collect passages", "English Wikipedia, Myanmar"), ("Write and check Q&A", "teacher model, automatic checks"),
        ("Paraphrase questions", "limited subset, same answers")]
rowB = [("Repetition", "original questions only"), ("Augmentation", "originals + paraphrases"), ("Full data", "all training questions")]
rowD = [("Answer test questions", "each trained model"), ("Score answers", "exact match and token F1"), ("Compare conditions", "paired over questions")]
for i in range(3):
    cbox(X3[i], A, *rowA[i]); cbox(X3[i], B, *rowB[i]); cbox(X3[i], D, *rowD[i])
    if i < 2:
        arr((X3[i] + W3, A + BH / 2), (X3[i + 1], A + BH / 2))
        arr((X3[i] + W3, D + BH / 2), (X3[i + 1], D + BH / 2))
# data bus into the three conditions
bus = (A + B + BH) / 2
ax.plot([X3[2] + W3 / 2, X3[2] + W3 / 2], [A, bus], color=INK, lw=0.8)
ax.plot([X3[0] + W3 / 2, X3[2] + W3 / 2], [bus, bus], color=INK, lw=0.8)
for i in range(3):
    arr((X3[i] + W3 / 2, bus), (X3[i] + W3 / 2, B + BH))
    arr((X3[i] + W3 / 2, B), (X3[i] + W3 / 2, Cc + BH))
cbox(X3[0], Cc, "LoRA fine-tuning of the student", "same base model, token budget and settings for every condition", w=X3[2] + W3 - X3[0])
arr((X3[0] + W3 / 2, Cc), (X3[0] + W3 / 2, D + BH))
save(fig, "fig3_1_workflow")

# Figure 3.2 - splits and topics
audit = json.loads((ROOT / "research/data_audit.json").read_text())
fig, (a1, a2) = plt.subplots(1, 2, figsize=(W, 2.4), gridspec_kw={"width_ratios": [1, 1.25], "wspace": 0.35})
a1.barh(["Test", "Validation", "Training"], [80, 40, 160], color=[FILL, FILL, FILL], edgecolor=LINE, height=0.55)
a1.barh(["Training"], [40], color=BLUE, height=0.55)
for y, v in zip([0, 1, 2], [80, 40, 160]):
    a1.text(v + 3, y, str(v), va="center", fontsize=8.5, color=INK)
a1.text(163, 1.62, "blue = 40 limited", fontsize=7, color=BLUE, ha="right")
a1.set_xlim(0, 185); a1.set_xlabel("articles (one question each)"); a1.set_title("Splits", fontsize=9, loc="left", weight="bold", color=INK)
topics = sorted(audit["topics"]["train"], key=lambda t: -sum(audit["topics"][s][t] for s in audit["topics"]))
import numpy as np
x = np.arange(len(topics)); bw2 = 0.27
for k, (s, c) in enumerate([("train", INK), ("validation", "#9a9a9a"), ("test", BLUE)]):
    a2.bar(x + (k - 1) * bw2, [audit["topics"][s][t] for t in topics], bw2, color=c, label=s.capitalize())
a2.set_xticks(x); a2.set_xticklabels(topics, rotation=40, ha="right", fontsize=7.5)
a2.set_ylabel("articles"); a2.legend(frameon=False, fontsize=7, ncol=3, loc="upper right"); a2.set_ylim(0, 31)
a2.set_title("Topics per split", fontsize=9, loc="left", weight="bold", color=INK)
save(fig, "fig3_2_splits")

# Figure 3.3 - checking: originals and paraphrases
def reasons(path, mapping):
    c = Counter()
    for line in open(path):
        e = json.loads(line)["error"]
        c[next((v for k, v in mapping if e.startswith(k)), "Other")] += 1
    return c
orig = reasons(DATA / "rejected.jsonl", [
    ("Independent answer", "Second answer didn't match"), ("Answer is absent", "Answer not in passage / leaked"),
    ("Keep reference", "Non-English answer"), ("Answer must be", "Answer too long"), ("Duplicate", "Duplicate question")])
para = reasons(DATA / "rejected_variants.jsonl", [
    ("Answer changed", "Answer changed / same wording"), ("Question-only rewrite failed", "Second answer didn't match"),
    ("Paraphrase failed", "Second answer didn't match"), ("Expected one", "Not one clean question"),
    ("Question-only rewrite dup", "Answer changed / same wording")])
n_orig, n_var = sum(1 for _ in open(DATA / "originals.jsonl")), sum(1 for _ in open(DATA / "variants.jsonl"))
fig, axes = plt.subplots(1, 2, figsize=(W, 2.5), gridspec_kw={"wspace": 0.95})
for a, (title, kept, c) in zip(axes, [("Question-answer pairs", n_orig, orig), ("Paraphrases", n_var, para)]):
    items = [(k, v) for k, v in c.most_common() if v >= 3]
    other = sum(c.values()) - sum(v for _, v in items)
    if other: items.append(("Other", other))
    labels = ["Kept"] + [k for k, _ in items]; vals = [kept] + [v for _, v in items]
    y = np.arange(len(labels))[::-1]
    a.barh(y, vals, color=[BLUE] + [FILL] * len(items), edgecolor=[BLUE] + [LINE] * len(items), height=0.6)
    for yy, v in zip(y, vals): a.text(v + max(vals) * 0.02, yy, str(v), va="center", fontsize=8)
    a.set_yticks(y); a.set_yticklabels(labels, fontsize=7.5); a.set_xlim(0, max(vals) * 1.18)
    a.set_title(f"{title}: {kept} of {kept + sum(c.values())} kept", fontsize=9, loc="left", weight="bold", color=INK)
save(fig, "fig3_3_checks")

# Figure 3.4 - format of one item (classic)
SERIF = {"family": "Times New Roman"}
fig, ax = canvas(2.5)
ax.add_patch(plt.Rectangle((0.005, 0.02), 0.99, 0.96, fc="white", ec=INK, lw=0.8))
def lab(y, t): ax.text(0.03, y, t, fontsize=8.5, weight="bold", fontdict=SERIF)
def body(y, t, **k): ax.text(0.03, y, t, fontsize=9.5, va="top", linespacing=1.4, fontdict=SERIF, **k)
lab(0.89, "Passage")
body(0.84, "As Minsontaung Wildlife Sanctuary is located in the rain shadow of the Arakan Mountains, it harbours\ndry forest dominated by Acacia catechu, Acacia leucophloea, Acacia arabica, Tectona hamiltoniana\nand Terminalia oliveri.")
ax.plot([0.03, 0.97], [0.55, 0.55], color=INK, lw=0.4)
lab(0.47, "Original question"); body(0.42, "What type of forest dominates the Minsontaung Wildlife Sanctuary?")
ax.text(0.97, 0.47, "Answer", fontsize=8.5, weight="bold", ha="right", fontdict=SERIF)
ax.text(0.97, 0.42, "dry forest", fontsize=10.5, style="italic", ha="right", va="top", fontdict=SERIF)
lab(0.28, "Paraphrases (augmentation only)")
body(0.23, "Which type of forest dominates the Minsontaung Wildlife Sanctuary?\nThe Minsontaung Wildlife Sanctuary is primarily characterized by which type of forest?", style="italic")
save(fig, "fig3_4_example")

# Figure 3.5 - paraphrase yield per question
per = Counter(Counter(json.loads(l)["parent_id"] for l in open(DATA / "variants.jsonl")).get(i, 0)
              for i in json.loads((DATA / "manifest.json").read_text())["limited_ids"])
fig, a = plt.subplots(figsize=(W, 1.7))
labs = ["2 paraphrases", "1 paraphrase", "0 paraphrases"]; vals = [per[2], per[1], per[0]]
a.barh(labs[::-1], vals[::-1], color=[FILL, FILL, BLUE], edgecolor=[LINE, LINE, BLUE], height=0.55)
for yy, v in enumerate(vals[::-1]): a.text(v + 0.5, yy, f"{v} questions", va="center", fontsize=8)
a.set_xlim(0, 42); a.set_xlabel("limited-subset questions (40 total)")
save(fig, "fig3_5_yield")

# Figure 3.6 - same budget, different pools + learning-rate shape (no numbers)
SERIF = {"family": "Times New Roman"}
fig, (a1, a2) = plt.subplots(1, 2, figsize=(W, 2.2), gridspec_kw={"width_ratios": [1.25, 1], "wspace": 0.35})
conds = ["Repetition", "Augmentation", "Full data"]
pools = ["limited originals", "limited originals + paraphrases", "all training questions"]
a1.barh(conds[::-1], [1] * 3, color="white", edgecolor=INK, height=0.55, lw=0.8)
for yy, ptxt in enumerate(pools[::-1]):
    a1.text(0.03, yy, ptxt, va="center", fontsize=9, fontdict=SERIF)
a1.set_xlim(0, 1); a1.set_xticks([]); a1.set_xlabel("same input-token budget", fontdict=SERIF, fontsize=9, color=INK)
a1.set_title("Training data per condition", fontsize=10, loc="left", weight="bold", fontdict=SERIF, color=INK)
for lab in a1.get_yticklabels(): lab.set_fontfamily("Times New Roman"); lab.set_fontsize(9.5); lab.set_color(INK)
steps = np.arange(256); warm = 26
lr = [0.1 + 0.9 * s_ / warm if s_ < warm else 0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * (s_ - warm) / (255 - warm))) for s_ in steps]
a2.plot(steps, lr, color=INK, lw=1.3); a2.set_ylim(0, 1.1); a2.set_xlim(0, 255)
a2.set_xticks([]); a2.set_yticks([])
a2.set_xlabel("training steps", fontdict=SERIF, fontsize=9, color=INK); a2.set_ylabel("learning rate", fontdict=SERIF, fontsize=9, color=INK)
a2.set_title("Learning-rate schedule", fontsize=10, loc="left", weight="bold", fontdict=SERIF, color=INK)
a2.text(warm + 6, 1.02, "warm-up", fontsize=8.5, style="italic", fontdict=SERIF)
a2.text(150, 0.62, "cosine decay", fontsize=8.5, style="italic", fontdict=SERIF)
save(fig, "fig3_6_budget")

# Figure 3.7 - how EM and F1 treat different answers (qualitative)
SERIF = {"family": "Times New Roman"}
fig, ax = canvas(1.9)
rows_ = [("Model output  (reference: \u201cdry forest\u201d)", "Exact match", "Token F1"),
         ("\u201cDry forest.\u201d", "correct", "full credit"),
         ("\u201cA dry forest dominated by Acacia\u201d", "wrong", "partial credit"),
         ("\u201crain forest\u201d", "wrong", "partial credit"),
         ("\u201cAcacia catechu\u201d", "wrong", "no credit")]
xs_ = [0.02, 0.62, 0.82]; ys_ = [0.86, 0.68, 0.50, 0.32, 0.14]
for j, (r, y) in enumerate(zip(rows_, ys_)):
    for x, t in zip(xs_, r):
        ax.text(x, y, t, va="center", fontsize=9.5, weight="bold" if j == 0 else "normal", fontdict=SERIF)
ax.plot([0.01, 0.99], [0.97, 0.97], color=INK, lw=1.1); ax.plot([0.01, 0.99], [0.77, 0.77], color=INK, lw=0.6)
ax.plot([0.01, 0.99], [0.04, 0.04], color=INK, lw=1.1)
save(fig, "fig3_7_scoring")

# Figure 3.8 - pilot run (validation only, preliminary)
pilot = [("Unadapted", 0.00, 25.82), ("Repetition", 50.00, 66.15), ("Augmentation", 52.50, 68.45), ("Full data", 57.50, 72.90)]
fig, a = plt.subplots(figsize=(W, 2.3))
x = np.arange(4); bw3 = 0.36
em = a.bar(x - bw3 / 2, [p[1] for p in pilot], bw3, color=INK, label="Exact match %")
f = a.bar(x + bw3 / 2, [p[2] for p in pilot], bw3, color=BLUE, label="Token F1 %")
for bars in (em, f):
    for b in bars: a.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.5, f"{b.get_height():.1f}", ha="center", fontsize=7.5)
a.set_xticks(x); a.set_xticklabels([p[0] for p in pilot]); a.set_ylim(0, 85); a.set_ylabel("score (%)")
a.legend(frameon=False, fontsize=7.5, ncol=2, loc="upper left")
a.text(3.55, 80, "16,384 tokens · seed 17 · 40 validation questions", ha="right", fontsize=7, color=MUTED)
save(fig, "fig3_8_pilot")

print("figures:", sorted(p.name for p in OUT.glob("*.png")))
