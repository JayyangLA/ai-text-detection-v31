"""Render README charts directly from the completed paired-analysis JSON files."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/controls"
FIGURES = ROOT / "deliverables/figures"
INK = "#152642"
BASE = "#536984"
CHANGED = "#00776d"


def read_result(path):
    return json.loads((RESULTS / path).read_text(encoding="utf-8"))


def save(fig, name):
    fig.savefig(FIGURES / name, metadata={"Date": None}, bbox_inches="tight", pad_inches=0.23)
    plt.close(fig)


def coverage(sr):
    r = read_result("r_live/paired_analysis.json")["total"]["quality"]
    m = read_result("m_live/paired_analysis.json")["by_submission_batch"]["canonical"]
    panels = (
        ("R · Replace one passage", "16 pairs · target facts (out of 28)",
         ("Original", "Replacement"), (r["target_before"], r["target_after"]), 28),
        ("M · Keep review feedback", f"{m['n']} pairs · all facts",
         ("Empty feedback", "With feedback"), (m["quality"]["correct_before"], m["quality"]["correct_after"]), 115),
        ("SR · Add a plan", f"{sr['n']} pairs · all facts",
         ("R (no plan)", "SR (plan)"), (sr["quality"]["correct_before"], sr["quality"]["correct_after"]), 440),
    )
    fig, axes = plt.subplots(figsize=(9.2, 3.8), ncols=3, layout="constrained")
    fig.suptitle("Correct fact coverage across three paired controls", x=0, ha="left", fontweight="bold")
    for ax, (title, subtitle, arms, values, limit) in zip(axes, panels):
        ax.set_title(f"{title}\n{subtitle}", fontsize=10, loc="left", pad=13, linespacing=1.5)
        bars = ax.bar(range(len(values)), values, width=.60, color=[BASE, CHANGED])
        ax.bar_label(bars, padding=3, color=INK, fontweight="bold")
        ax.set_xticks(range(len(arms)), arms, fontsize=8.5)
        ax.set_ylim(0, limit)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dbe4eb", linewidth=.8)
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.tick_params(axis="both", length=0)
    save(fig, "coverage.svg")


def detector_intervals(by_model, metric, title, xlabel):
    detectors = {
        "fast_gpt2": "Fast-GPT2", "desklib": "Desklib", "roberta": "RoBERTa",
        "superannotate": "SuperAnnotate", "radar": "RADAR", "mage": "MAGE",
    }
    models = (
        ("qwen3.6-plus-2026-04-02", "Qwen", BASE, "o", -.14),
        ("deepseek-v4-flash-0731", "DeepSeek", CHANGED, "s", .14),
    )
    fig, ax = plt.subplots(figsize=(8.8, 4.2), layout="constrained")
    ax.set_title(title, loc="left", fontweight="bold", pad=30)
    ax.axvline(0, color="#536984", linewidth=1, linestyle="--")
    for model, label, color, marker, offset in models:
        for i, key in enumerate(detectors):
            stat = by_model[model]["detectors"][key][f"delta_{metric}"]
            center = stat["estimate"] * 100
            lo, hi = (v * 100 for v in stat["ci95"])
            ax.errorbar(center, i + offset, xerr=[[center - lo], [hi - center]],
                        color=color, marker=marker, markersize=5, capsize=3,
                        label=label if i == 0 else None)
    ax.set_yticks(range(len(detectors)), detectors.values())
    ax.invert_yaxis()
    ax.set_xlabel(xlabel, labelpad=9)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#dbe4eb", linewidth=.8)
    ax.spines[["right", "top", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1.015), ncols=2, frameon=False)
    save(fig, f"sr-{metric}.svg")


if __name__ == "__main__":
    FIGURES.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": INK, "axes.titlecolor": INK,
                         "xtick.color": INK, "ytick.color": INK, "svg.hashsalt": "b31-readme"})
    archived = read_result("sr/live_analysis/paired_analysis.json")["analysis"]["strata"]["same_batch|plan_used"]
    coverage(archived["summary"])
    by_model = archived["paired_bootstrap_by_model"]
    detector_intervals(by_model, "auroc", "How adding a plan changed detector AUROC",
                       "AUROC change, SR − R (percentage points) · 95% paired bootstrap intervals")
    detector_intervals(by_model, "fnr", "How adding a plan changed the false-negative rate",
                       "FNR change, SR − R (percentage points) · Positive = more missed detections")
