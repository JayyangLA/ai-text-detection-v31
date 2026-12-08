"""Render README charts directly from the completed paired-analysis JSON files."""
from collections import Counter
from itertools import groupby
import json
from pathlib import Path
from textwrap import wrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/controls"
FIGURES = ROOT / "deliverables/figures"
INK = "#152642"
BASE = "#536984"
CHANGED = "#00776d"
DETECTORS = {
    "fast_gpt2": "Fast-GPT2", "desklib": "Desklib", "roberta": "RoBERTa",
    "superannotate": "SuperAnnotate", "radar": "RADAR", "mage": "MAGE",
}
LOSS_REASONS = (
    ("absent", "Missing from plan", "#536984"),
    ("partial", "Only partly planned", "#9b5517"),
    ("incorrect", "Incorrect in plan", "#914052"),
)
GAIN_PATHS = (
    ("plan_carried_through", "Fact fully planned and written", CHANGED),
    ("writer_completed_partial", "Writer completed partial plan", "#477742"),
    ("writer_supplied", "Writer added independently", "#664388"),
)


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
    models = (
        ("qwen3.6-plus-2026-04-02", "Qwen", BASE, "o", -.14),
        ("deepseek-v4-flash-0731", "DeepSeek", CHANGED, "s", .14),
    )
    fig, ax = plt.subplots(figsize=(8.8, 4.2), layout="constrained")
    ax.set_title(title, loc="left", fontweight="bold", pad=30)
    ax.axvline(0, color="#536984", linewidth=1, linestyle="--")
    for model, label, color, marker, offset in models:
        for i, key in enumerate(DETECTORS):
            stat = by_model[model]["detectors"][key][f"delta_{metric}"]
            center = stat["estimate"] * 100
            lo, hi = (v * 100 for v in stat["ci95"])
            ax.errorbar(center, i + offset, xerr=[[center - lo], [hi - center]],
                        color=color, marker=marker, markersize=5, capsize=3,
                        label=label if i == 0 else None)
    ax.set_yticks(range(len(DETECTORS)), DETECTORS.values())
    ax.invert_yaxis()
    ax.set_xlabel(xlabel, labelpad=9)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#dbe4eb", linewidth=.8)
    ax.spines[["right", "top", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1.015), ncols=2, frameon=False)
    save(fig, f"sr-{metric}.svg")


def alarm_rates():
    r = read_result("r_live/paired_analysis.json")["total"]
    m = read_result("m_live/paired_analysis_incomplete.json")["total"]
    panels = (
        ("R · Replace one passage", "Original → replacement", r),
        ("M · Keep review feedback", "Empty → with feedback · first batch", m),
    )
    arms = (("alarm_before", "Before", BASE, -.16), ("alarm_after", "After", CHANGED, .16))
    fig, axes = plt.subplots(figsize=(9.2, 4.3), ncols=2, sharex=True, layout="constrained")
    fig.suptitle("Detector alarm rates in the R and M controls", x=0, ha="left", fontweight="bold")
    for ax, (title, direction, group) in zip(axes, panels):
        n = group["n"]
        ax.set_title(f"{title} · {n} pairs\n{direction}", loc="left", fontsize=10.5, pad=9, linespacing=1.5)
        for field, label, color, offset in arms:
            values = [100 * group["detectors"][detector][field] / n for detector in DETECTORS]
            bars = ax.barh([i + offset for i in range(len(DETECTORS))], values, height=.26,
                           color=color, label=label)
            ax.bar_label(bars, fmt="%.1f%%", padding=4, fontsize=8.5, color=color)
        ax.set_yticks(range(len(DETECTORS)), DETECTORS.values())
        ax.set_ylim(len(DETECTORS) - .45, -.55)
        ax.set_xlim(0, 100)
        ax.set_xticks(range(0, 101, 20))
        ax.set_xlabel("Alarm rate (%)")
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#dbe4eb", linewidth=.8)
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[1].legend(loc="lower right", ncols=2, frameon=False)
    save(fig, "rm-alarm-rates.svg")


def core_fact_changes():
    summary = read_result("sr/fact_trace/summary.json")
    gain, loss = (summary["by_direction"][direction] for direction in ("gain", "loss"))
    fig, ax = plt.subplots(figsize=(8.7, 2.9), layout="constrained")
    fig.suptitle("SR vs. R: gains and losses in key fact coverage", x=0, ha="left", fontweight="bold")
    ax.set_title(f"Complete coverage changes across {summary['archived_pairs']} answer pairs", loc="left", fontsize=10.5)
    for row, trace, field, categories in ((0, gain, "path", GAIN_PATHS),
                                          (1, loss, "planner", LOSS_REASONS)):
        start = 0
        for key, label, color in categories:
            count = trace[field].get(key, 0)
            ax.barh(row, count, left=start, height=.48, color=color, label=label)
            if count:
                ax.text(start + count / 2, row, str(count), ha="center", va="center",
                        color="white", fontweight="bold")
            start += count
        if start != trace["events"]:
            raise ValueError("Trace categories do not account for all key fact changes")
        ax.text(start + .65, row, str(start), va="center", fontweight="bold")
    ax.set_yticks((0, 1), ("Gained", "Lost"))
    ax.set_ylim(1.5, -.5)
    ax.set_xlim(0, 54)
    ax.set_xlabel("Number of changes")
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#dbe4eb", linewidth=.8)
    ax.spines[["right", "top", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    handles, labels = ax.get_legend_handles_labels()
    order = (0, 3, 1, 4, 2, 5)
    ax.legend([handles[i] for i in order], [labels[i] for i in order], loc="upper center",
              bbox_to_anchor=(.5, -.31), ncols=3, frameon=False, fontsize=9)
    save(fig, "sr-core-fact-changes.svg")


def core_fact_changes_by_generator(by_model):
    models = (("qwen3.6-plus-2026-04-02", "Qwen"), ("deepseek-v4-flash-0731", "DeepSeek"))
    groups = [(label, by_model[model]) for model, label in models]
    questions = read_result("sr/fact_trace/audit.json")
    changes = Counter(
        (pair["model"], event["direction"],
         event["trace"]["path" if event["direction"] == "gain" else "plan_status"])
        for question in questions for pair in question["pairs"] for event in pair["events"]
    )
    fig, ax = plt.subplots(figsize=(8.7, 2.9), layout="constrained")
    fig.suptitle("SR vs. R: key fact changes by generator", x=0, ha="left", fontweight="bold")
    ax.set_title("Complete key fact coverage · upper bar gained, lower bar lost", loc="left", fontsize=10.5)
    for direction, field, offset, categories in (("gain", "added_core", -.17, GAIN_PATHS),
                                                  ("loss", "lost_core", .17, LOSS_REASONS)):
        rows = [i + offset for i in range(len(groups))]
        starts = [0] * len(groups)
        for status, label, color in categories:
            counts = [changes[model, direction, status] for model, _ in models]
            ax.barh(rows, counts, left=starts, height=.29, color=color, label=label)
            for y, start, count in zip(rows, starts, counts):
                if count:
                    ax.text(start + count / 2, y, str(count), ha="center", va="center",
                            color="white", fontweight="bold")
            starts = [start + count for start, count in zip(starts, counts)]
        if starts != [group["quality"][field] for _, group in groups]:
            raise ValueError(f"Trace categories do not account for each generator's {direction} count")
        for y, total in zip(rows, starts):
            ax.text(total + .15, y, str(total), va="center", color=INK, fontweight="bold")
    ax.set_yticks(range(len(groups)), [f"{label}\n{group['n']} pairs" for label, group in groups])
    ax.set_ylim(len(groups) - .5, -.5)
    ax.set_xlim(0, 32)
    ax.set_xticks(range(0, 31, 5))
    ax.set_xlabel("Number of changes")
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#dbe4eb", linewidth=.8)
    ax.spines[["right", "top", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    handles, labels = ax.get_legend_handles_labels()
    order = (0, 3, 1, 4, 2, 5)
    ax.legend([handles[i] for i in order], [labels[i] for i in order], loc="upper center",
              bbox_to_anchor=(.5, -.31), ncols=3, frameon=False, fontsize=9)
    save(fig, "sr-core-fact-changes-by-generator.svg")


def planner_controls():
    cohort = read_result("planner/readme_summary.json")["same_batch"]
    treatments = cohort["comparisons"]
    baseline_label = "Original SR"
    variants = (("requirements", "Requirements\nfirst", CHANGED),
                ("evidence", "Point-by-point\ncheck", "#9b5517"))
    labels = [baseline_label, *(label for _, label, _ in variants)]
    colors = [BASE, *(color for _, _, color in variants)]
    panels = (
        ("core_facts", "Key facts fully covered", "Coverage occurrences"),
        ("confirmed_errors", "Confirmed errors", "Error occurrences"),
        ("no_plan_writers", "Writer fallback to no plan", "Drafts using fallback"),
    )
    fig, axes = plt.subplots(nrows=2, ncols=2, figsize=(9.2, 5.8), layout="constrained")
    fig.suptitle(f"Planner changes vs. original SR · {cohort['pairs_per_comparison']} same-batch pairs per comparison",
                 x=0, ha="left", fontweight="bold")
    for ax, (field, title, ylabel) in zip(axes.flat, panels):
        before = treatments["requirements"][field][0]
        if before != treatments["evidence"][field][0]:
            raise ValueError("The two Planner comparisons must use the same original SR baseline")
        values = [before, *(treatments[key][field][1] for key, _, _ in variants)]
        bars = ax.bar(labels, values, width=.54, color=colors)
        ax.bar_label(bars, padding=4, color=INK, fontweight="bold")
        ax.set_title(title, loc="left", fontweight="bold", fontsize=11)
        ax.set_ylabel(ylabel)
        ax.set_ylim(0, max(values) * 1.23)
        ax.tick_params(axis="both", length=0)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dbe4eb", linewidth=.8)
        ax.spines[["right", "top", "left"]].set_visible(False)
    ax = axes[1, 1]
    ax.set_title("SuperAnnotate AUROC · 95% paired intervals", loc="left", fontweight="bold", fontsize=11)
    ax.axvline(0, color=BASE, linewidth=1, linestyle="--")
    for i, ((key, _, color), marker) in enumerate(zip(variants, ("o", "s"))):
        stat = treatments[key]["superannotate_auroc_change_pp"]
        estimate = stat["estimate"]
        lo, hi = stat["ci95"]
        ax.errorbar(estimate, i, xerr=[[estimate - lo], [hi - estimate]], color=color,
                    marker=marker, markersize=5, capsize=3)
    ax.set_yticks(range(len(variants)), [label.replace("\n", " ") for _, label, _ in variants])
    ax.set_ylim(1.65, -.65)
    ax.set_xlabel("Change vs. original SR (percentage points)")
    ax.spines[["right", "top", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    save(fig, "planner-controls.svg")


def planner_evidence_groups():
    cohort = read_result("planner/readme_evidence_groups.json")["same_batch"]
    rows = cohort["by_generator"]
    group_labels = {"identical": "Identical input", "points_dropped": "Points dropped", "fallback": "Fallback"}
    models = {"Qwen": (BASE, "o"), "DeepSeek": (CHANGED, "s")}
    labels = [f"{group_labels[row['group']]} · {row['model']} ({row['pairs']})" for row in rows]
    y = range(len(rows))
    fig, axes = plt.subplots(ncols=4, sharey=True, figsize=(12.2, 4.2), layout="constrained")
    fig.suptitle(f"Point-by-point check vs. original SR · {cohort['overall']['pairs']} same-batch pairs",
                 x=0, ha="left", fontweight="bold")
    count_ax = axes[0]
    count_ax.set_title("Key facts lost / gained", loc="left", fontweight="bold", fontsize=10.5)
    count_ax.set_xlabel("Coverage occurrences")
    for field, sign, color in (("core_lost", -1, "#914052"), ("core_added", 1, CHANGED)):
        values = [sign * row[field] for row in rows]
        bars = count_ax.barh(y, values, height=.48, color=color, zorder=3)
        count_ax.bar_label(bars, labels=[str(abs(n)) if n else "" for n in values], padding=3, fontsize=9)
    for i, row in enumerate(rows):
        if row["core_added"] == row["core_lost"] == 0:
            count_ax.annotate("0", (0, i), xytext=(3, 0), textcoords="offset points",
                              va="center", fontsize=9)
    count_ax.margins(x=.20)
    panels = (
        ("Net key facts", "Change per pair", [r["quality_mean_delta"]["core"] for r in rows]),
        ("Confirmed errors", "Change per pair", [r["quality_mean_delta"]["errors"] for r in rows]),
        ("SuperAnnotate AUROC", "Change (percentage points)", [r["superannotate_auroc_change_pp"] for r in rows]),
    )
    for ax, (title, xlabel, estimates) in zip(axes[1:], panels):
        ax.set_title(title + "\n95% paired intervals", loc="left", fontweight="bold", fontsize=10.5)
        ax.set_xlabel(xlabel)
        for i, (row, stat) in enumerate(zip(rows, estimates)):
            color, marker = models[row["model"]]
            estimate = stat["estimate"]
            lo, hi = stat["ci95"]
            ax.errorbar(estimate, i, xerr=[[estimate - lo], [hi - estimate]],
                        color=color, marker=marker, markersize=4.5, capsize=3, zorder=3)
    count_ax.set_yticks(y, labels)
    count_ax.set_ylim(len(rows) - .55, -.45)
    separators = [i - .5 for i, (prev, row) in enumerate(zip(rows, rows[1:]), start=1)
                  if prev["group"] != row["group"]]
    for ax in axes:
        ax.axvline(0, color=BASE, linewidth=1, linestyle="--")
        for y_separator in separators:
            ax.axhline(y_separator, color="#dbe4eb", linewidth=.8)
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0, labelsize=9.5)
    save(fig, "planner-evidence-groups.svg")


def planner_identical_writer_diagnostic():
    data = read_result("planner/readme_identical_writer.json")
    order_keys = ("baseline_sr", "evidence_sr")
    strata = [data["by_order"], *data["by_model_seed"]]
    strata_labels = ["All pairs", *(f"{r['model']} · {r['seed']}" for r in strata[1:])]
    fig, (forest, leave_one) = plt.subplots(ncols=2, figsize=(11.4, 4.4), layout="constrained")
    fig.suptitle(f"SuperAnnotate · {data['pairs']} pairs with identical Writer requests and no fallback",
                 x=0, ha="left", fontweight="bold")
    forest.set_title("By generator, seed and submission order", loc="left", fontweight="bold", fontsize=11)
    forest.axvline(0, color=BASE, linewidth=1, linestyle="--")
    for key, label, color, marker, offset in (
        ("baseline_sr", "Original SR first", BASE, "o", -.15),
        ("evidence_sr", "Checked arm first", CHANGED, "s", .15),
    ):
        for i, row in enumerate(strata):
            stat = row[key]["delta_auroc_pp"]
            estimate = stat["estimate"]
            lo, hi = stat["ci95"]
            forest.errorbar(estimate, i + offset, xerr=[[estimate - lo], [hi - estimate]],
                            color=color, marker=marker, markersize=5, capsize=3,
                            label=label if i == 0 else None)
    counts = ["/".join(str(row[key]["pairs"]) for key in order_keys) for row in strata]
    forest.set_yticks(range(len(strata)), [f"{label}  ({n})" for label, n in zip(strata_labels, counts)])
    forest.set_ylim(len(strata) - .5, -.5)
    forest.set_xlabel("Checked − original SR (pp) · 95% paired intervals")
    forest.set_axisbelow(True)
    forest.grid(axis="y", color="#dbe4eb", linewidth=.8)
    forest.legend(loc="lower center", bbox_to_anchor=(.5, -.29), ncols=2, frameon=False, fontsize=9)

    rows = data["leave_one_question_out"]
    estimate = data["overall_auroc_pp"]["delta"]["estimate"]
    questions = [int(row["question"]) for row in rows]
    deltas = [row["delta_auroc_pp"] for row in rows]
    leave_one.set_title("Leave one question out", loc="left", fontweight="bold", fontsize=11)
    leave_one.axhline(estimate, color=BASE, linestyle="--", linewidth=1)
    leave_one.scatter(questions, deltas, color=CHANGED, s=14, zorder=3)
    leave_one.text(40, 3.16, f"Dashed line: all pairs ({estimate:+.3f})",
                   ha="right", color=BASE, fontsize=9)
    for i, offset, vertical in ((deltas.index(min(deltas)), -.11, "top"),
                                (deltas.index(max(deltas)), .11, "bottom")):
        leave_one.scatter(questions[i], deltas[i], color=CHANGED, s=36, zorder=4)
        leave_one.text(questions[i], deltas[i] + offset, f"Q{questions[i]:02d}: {deltas[i]:+.3f}",
                       ha="center", va=vertical, fontsize=9)
    leave_one.set_xticks((1, 5, 10, 15, 20, 25, 30, 35, 40))
    leave_one.set_xlim(0, 41)
    leave_one.set_ylim(0, 3.35)
    leave_one.set_xlabel("Excluded question")
    leave_one.set_ylabel("Remaining AUROC change (pp)")
    leave_one.set_axisbelow(True)
    leave_one.grid(axis="y", color="#dbe4eb", linewidth=.8)
    for ax in (forest, leave_one):
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
    save(fig, "planner-identical-writer-diagnostic.svg")


def planner_identical_writer_contributions():
    data = read_result("planner/readme_identical_writer_contributions.json")
    contributions = data["by_question"]
    exclusions = data["cumulative_exclusions"]
    highlighted = set(exclusions[-1]["excluded"])
    fig, (ranked, forest) = plt.subplots(nrows=2, figsize=(10, 6.1), layout="constrained")
    fig.suptitle(f"SuperAnnotate · question contributions across {exclusions[0]['pairs']} identical-request pairs",
                 x=0, ha="left", fontweight="bold")
    questions = [row["question"] for row in contributions]
    values = [row["contribution_pp"] for row in contributions]
    colors = [CHANGED if q in highlighted else BASE for q in questions]
    ranked.bar(questions, values, width=.74, color=colors, zorder=3)
    ranked.set_title("Question contribution to the overall AUROC change", loc="left", fontweight="bold", fontsize=11)
    ranked.set_ylabel("Contribution (pp)")
    ranked.set_xlabel("Question ID · ranked by signed contribution")
    ranked.tick_params(axis="x", length=0, labelsize=8)
    for tick in ranked.get_xticklabels():
        if tick.get_text() in highlighted:
            tick.set_color(CHANGED)
            tick.set_fontweight("bold")
    ranked.axhline(0, color=BASE, linewidth=1)
    ranked.set_axisbelow(True)
    ranked.grid(axis="y", color="#dbe4eb", linewidth=.8)
    share = exclusions[-1]["removed_fraction_of_original_net"]
    ranked.text(.98, .91, f"Q21, Q22 and Q23: {share:.1%} of the net change",
                transform=ranked.transAxes, ha="right", va="top", fontsize=9.5)

    forest.set_title("AUROC change after cumulative exclusions", loc="left", fontweight="bold", fontsize=11)
    forest.axvline(0, color=BASE, linewidth=1, linestyle="--")
    labels = []
    for i, row in enumerate(exclusions):
        stat = row["delta_auroc_pp"]
        estimate = stat["estimate"]
        lo, hi = stat["ci95"]
        color = CHANGED if row["excluded"] else BASE
        forest.errorbar(estimate, i, xerr=[[estimate - lo], [hi - estimate]], color=color,
                        marker="o", markersize=5, capsize=3)
        forest.annotate(f"{estimate:+.3f}", (hi, i), xytext=(7, 0), textcoords="offset points",
                        va="center", color=color, fontsize=9)
        name = "Remove " + ", ".join(row["excluded"]) if row["excluded"] else "All questions"
        labels.append(f"{name}  ({row['pairs']} pairs)")
    forest.set_yticks(range(len(labels)), labels)
    forest.set_ylim(len(labels) - .52, -.48)
    forest.margins(x=.17)
    forest.set_xlabel("Checked − original SR (pp) · 95% paired intervals")
    forest.set_axisbelow(True)
    forest.grid(axis="y", color="#dbe4eb", linewidth=.8)
    for ax in (ranked, forest):
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
    save(fig, "planner-identical-writer-contributions.svg")


def planner_identical_writer_order_exclusions():
    data = read_result("planner/readme_identical_writer_order_exclusions.json")
    rows = data["cumulative_exclusions"]
    fig, (groups, gap) = plt.subplots(ncols=2, sharex=True, sharey=True, figsize=(10.7, 3.75),
                                     layout="constrained")
    fig.suptitle("SuperAnnotate · submission order after cumulative question exclusions",
                 x=0, ha="left", fontweight="bold")
    groups.set_title("AUROC change in each order group", loc="left", fontweight="bold", fontsize=11)
    gap.set_title("Order gap · original SR first minus checked first", loc="left", fontweight="bold", fontsize=11)
    labels = []
    for i, row in enumerate(rows):
        name = "Remove " + ", ".join(row["excluded"]) if row["excluded"] else "All questions"
        counts = (row["baseline_sr_first"]["pairs"], row["checked_arm_first"]["pairs"])
        labels.append(f"{name}  ({counts[0]}/{counts[1]})")
        series = (
            (groups, row["baseline_sr_first"]["delta_auroc_pp"], -.15, BASE, "o", "Original SR first"),
            (groups, row["checked_arm_first"]["delta_auroc_pp"], .15, CHANGED, "s", "Checked arm first"),
            (gap, row["order_gap_pp"], 0, "#664388", "D", None),
        )
        for ax, stat, offset, color, marker, label in series:
            estimate = stat["estimate"]
            lo, hi = stat["ci95"]
            ax.errorbar(estimate, i + offset, xerr=[[estimate - lo], [hi - estimate]],
                        color=color, marker=marker, markersize=5, capsize=3,
                        label=label if i == 0 else None, zorder=3)
    groups.set_yticks(range(len(labels)), labels)
    groups.set_ylim(len(labels) - .5, -.5)
    groups.legend(loc="lower center", bbox_to_anchor=(.5, -.32), ncols=2, frameon=False, fontsize=9)
    groups.set_xlabel("Checked − original SR (pp) · 95% paired intervals")
    gap.set_xlabel("Difference between order groups (pp) · 95% paired intervals")
    for ax in (groups, gap):
        ax.axvline(0, color=BASE, linewidth=1, linestyle="--")
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dbe4eb", linewidth=.8)
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
    save(fig, "planner-identical-writer-order-exclusions.svg")


def planner_matched_order_exclusions():
    data = read_result("planner/readme_identical_writer_matched_order.json")
    rows = data["cumulative_exclusions"]
    fig, axes = plt.subplots(ncols=3, sharex=True, sharey=True, figsize=(11.2, 3.75),
                            layout="constrained")
    fig.suptitle(f"SuperAnnotate · {rows[0]['pairs']} matched opposite-order pairs",
                 x=0, ha="left", fontweight="bold")
    panels = (
        ("Qwen", BASE, "o", [row["by_generator"]["Qwen"]["order_gap_pp"] for row in rows]),
        ("DeepSeek", CHANGED, "s", [row["by_generator"]["DeepSeek"]["order_gap_pp"] for row in rows]),
        ("Qwen − DeepSeek", "#664388", "D", [row["qwen_minus_deepseek_order_gap_pp"] for row in rows]),
    )
    for ax, (title, color, marker, stats) in zip(axes, panels):
        ax.set_title(title, loc="left", fontweight="bold", fontsize=11)
        ax.axvline(0, color=BASE, linewidth=1, linestyle="--")
        for i, stat in enumerate(stats):
            estimate = stat["estimate"]
            lo, hi = stat["ci95"]
            ax.errorbar(estimate, i, xerr=[[estimate - lo], [hi - estimate]],
                        color=color, marker=marker, markersize=5, capsize=3, zorder=3)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dbe4eb", linewidth=.8)
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
        xlabel = "Difference in order gaps (pp)" if title == "Qwen − DeepSeek" else "Order gap (pp)"
        ax.set_xlabel(xlabel)
    labels = []
    for row in rows:
        name = "Remove " + ", ".join(row["excluded"]) if row["excluded"] else "All questions"
        qwen, deepseek = [row["by_generator"][model]["pairs"] for model in ("Qwen", "DeepSeek")]
        labels.append(f"{name}  ({qwen}/{deepseek})")
    axes[0].set_yticks(range(len(labels)), labels)
    axes[0].set_ylim(len(labels) - .5, -.5)
    fig.supxlabel("95% paired intervals · counts in parentheses are Qwen / DeepSeek pairs", fontsize=9.5)
    save(fig, "planner-matched-order-exclusions.svg")


def planner_matched_order_by_seed():
    data = read_result("planner/readme_identical_writer_seed_order.json")
    samples = data["exclusions"]
    seed_keys = ("1729", "2718")
    fig, axes = plt.subplots(ncols=2, sharex=True, figsize=(10.7, 3.55), layout="constrained")
    fig.suptitle(f"SuperAnnotate · {samples[0]['pairs']} matched opposite-order pairs by seed arrangement",
                 x=0, ha="left", fontweight="bold")
    series = (("Before exclusions", BASE, "o", -.14),
              ("After excluding Q21, Q22, Q23", CHANGED, "s", .14))
    for ax, model in zip(axes, ("Qwen", "DeepSeek")):
        ax.set_title(model, loc="left", fontweight="bold", fontsize=11)
        by_seed = [sample["by_generator"][model]["by_baseline_first_seed"] for sample in samples]
        labels = []
        for i, seed in enumerate(seed_keys):
            original, remaining = [sample[seed]["pairs"] for sample in by_seed]
            labels.append(f"SR first with seed {seed}\n({original}/{remaining} pairs)")
            for sample, (label, color, marker, offset) in zip(by_seed, series):
                stat = sample[seed]["order_gap_pp"]
                estimate = stat["estimate"]
                lo, hi = stat["ci95"]
                ax.errorbar(estimate, i + offset, xerr=[[estimate - lo], [hi - estimate]],
                            color=color, marker=marker, markersize=5, capsize=3,
                            label=label if i == 0 else None, zorder=3)
        ax.set_yticks(range(len(labels)), labels)
        ax.set_ylim(len(labels) - .5, -.5)
        ax.set_xlabel("Order gap (pp) · 95% paired intervals")
        ax.axvline(0, color=BASE, linewidth=1, linestyle="--")
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dbe4eb", linewidth=.8)
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].legend(loc="lower center", bbox_to_anchor=(.5, -.37), ncols=2, frameon=False, fontsize=9)
    save(fig, "planner-matched-order-by-seed.svg")


def planner_question_order_attribution():
    data = read_result("planner/readme_identical_writer_question_order_attribution.json")
    rows = data["exclusions"]
    fig, axes = plt.subplots(ncols=2, sharex=True, sharey=True, figsize=(10.7, 4.0),
                             layout="constrained")
    fig.suptitle(f"SuperAnnotate · single-question exclusions in {rows[0]['pairs']} opposite-order pairs",
                 x=0, ha="left", fontweight="bold")
    series = (("1729", BASE, "o", -.15), ("2718", CHANGED, "s", .15))
    for ax, model in zip(axes, ("Qwen", "DeepSeek")):
        memberships = [f"Q{r['question']} → {r['baseline_first_seed']}"
                       for r in data["question_assignments"] if r["model"] == model]
        ax.set_title(model + "\n" + " · ".join(memberships), loc="left", fontweight="bold", fontsize=10.5)
        for seed, color, marker, offset in series:
            for i, row in enumerate(rows):
                sample = row["by_generator"][model]["by_baseline_first_seed"][seed]
                stat = sample["order_gap_pp"]
                estimate = stat["estimate"]
                lo, hi = stat["ci95"]
                ax.errorbar(estimate, i + offset, xerr=[[estimate - lo], [hi - estimate]],
                            color=color, marker=marker, markersize=5, capsize=3,
                            label=f"SR first with seed {seed}" if i == 0 else None, zorder=3)
        ax.axvline(0, color=BASE, linewidth=1, linestyle="--")
        ax.set_xlabel("Order gap (pp) · 95% paired intervals")
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dbe4eb", linewidth=.8)
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
    labels = ["Remove " + ", ".join(r["excluded"]) if r["excluded"] else "All questions"
              for r in rows]
    axes[0].set_yticks(range(len(labels)), labels)
    axes[0].set_ylim(len(labels) - .5, -.5)
    axes[0].legend(loc="lower center", bbox_to_anchor=(.5, -.33), ncols=2, frameon=False, fontsize=9)
    save(fig, "planner-question-order-attribution.svg")


def planner_q23_qwen_diagnostic():
    data = read_result("planner/readme_identical_writer_q23_qwen.json")
    fig, axes = plt.subplots(ncols=2, sharex=True, figsize=(9.4, 3.35), layout="constrained")
    fig.suptitle(f"Question {data['question']} · {data['model']} · SuperAnnotate",
                 x=0, ha="left", fontweight="bold")
    for ax, pair in zip(axes, data["pairs"]):
        delta = pair["checked_minus_original_rank_win_pp"]
        ax.set_title(f"Seed {pair['seed']} · checked − original SR {delta:+.0f} pp",
                     loc="left", fontweight="bold", fontsize=10.5)
        labels = []
        for i, arm in enumerate(pair["arms"]):
            percent = arm["rank_win_percent"]
            color = BASE if arm["arm"] == "baseline_sr" else CHANGED
            ax.barh(i, percent, height=.54, color=color)
            ax.text(percent / 2, i - .075, f"{percent:.0f}%", color="white",
                    ha="center", va="center", fontweight="bold")
            ax.text(percent / 2, i + .095, f"Raw score {arm['raw_score']:.6f}",
                    color="white", ha="center", va="center", fontsize=9)
            labels.append(f"{arm['order']}. {arm['arm_label']}\n{arm['seconds_after_first']:+.3f} s")
        ax.set_yticks(range(len(labels)), labels)
        ax.set_ylim(len(labels) - .5, -.5)
        ax.set_xlim(0, 100)
        ax.set_xticks(range(0, 101, 20))
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#dbe4eb", linewidth=.8)
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
    fig.supxlabel(f"Rank wins against {data['human_answers']} human scores (%) · ties count half", fontsize=10)
    save(fig, "planner-q23-qwen-diagnostic.svg")


def scored_text_card(ax, arm, highlight):
    font_size = 9
    axis_width = ax.get_position().width * ax.figure.get_figwidth()
    char_width = .602 * font_size / (72 * axis_width)
    length = int(.90 / char_width)
    origin = .026
    ax.set_axis_off()
    ax.add_patch(Rectangle((0, 0), 1, 1, transform=ax.transAxes, facecolor="#f6f8fa",
                           edgecolor="#dbe4eb", linewidth=.8))
    header = f"{arm['order']}. {arm['arm_label']} · {arm['rank_win_percent']:.0f}% rank wins"
    ax.text(origin, .92, header, transform=ax.transAxes, fontweight="bold", va="center")
    tokens = f"{arm['scored_gpt2_tokens']}/{arm['full_gpt2_tokens']} tokens scored"
    ax.text(.97, .92, tokens, transform=ax.transAxes, ha="right", va="center", fontsize=9)
    text = arm["primary_text"]
    marks = [f["changed"] for f in arm["fragments"] for _ in f["text"]]
    offset = 0
    wrap_long_word = any(len(word) > length for word in text.split())
    for i, line in enumerate(wrap(text, width=length, break_long_words=wrap_long_word,
                                  break_on_hyphens=False)):
        start = text.index(line, offset)
        offset = start + len(line)
        x, y = origin, .80 - i * .058
        for changed, chars in groupby(zip(line, marks[start:offset]), key=lambda bit: bit[1]):
            part = "".join(c for c, _ in chars)
            advance = len(part) * char_width
            if changed and part.strip():
                ax.add_patch(Rectangle((x, y - .025), advance, .053, transform=ax.transAxes,
                                       facecolor=highlight, linewidth=0))
            x += advance
        ax.text(origin, y, line, transform=ax.transAxes, fontsize=font_size,
                fontfamily="DejaVu Sans Mono", va="center")
    grades = arm["core_fact_grades"]
    correct = ", ".join(f.upper() for f in grades["correct"])
    partial = ", ".join(f.upper() for f in grades["partial"])
    omitted = ", ".join(f.upper() for f in grades["omitted"])
    parts = [f"Correct {correct}"]
    if partial:
        parts.append(f"Partial {partial}")
    parts.extend((f"Omitted {omitted}", f"{len(arm['confirmed_errors'])} confirmed errors"))
    ax.text(origin, .08, "  ·  ".join(parts), transform=ax.transAxes, fontsize=9, fontweight="bold")


def planner_question_text_comparison(question, model):
    data = read_result(f"planner/readme_q{question}_{model}_text_comparison.json")
    fig, axes = plt.subplots(nrows=2, ncols=2, figsize=(11.4, 7.3))
    fig.subplots_adjust(left=.035, right=.965, top=.85, bottom=.05, wspace=.05, hspace=.075)
    fig.text(.035, .96, f"Question {data['question']} · {data['model']} · '{data['question_text']}'",
             fontweight="bold", fontsize=13, va="top")
    fig.text(.035, .919,
             "Exact scored text · Changed GPT-2 tokens highlighted: removed or rewritten (amber), added or rewritten (green)",
             fontsize=9.5, va="top")
    for column, pair in enumerate(data["pairs"]):
        fig.text(axes[0, column].get_position().x0, .867, f"Seed {pair['seed']}",
                 fontweight="bold", fontsize=11)
        for row, (arm, highlight) in enumerate(zip(pair["arms"], ("#fae1b9", "#cce9dc"))):
            scored_text_card(axes[row, column], arm, highlight)
    with plt.rc_context({"text.hinting": "none"}):
        save(fig, f"planner-q{question}-{model}-text-comparison.svg")


def planner_writer_pair_diagnostic(question):
    data = read_result(f"planner/readme_q{question}_pair_diagnostic.json")
    q21 = question == "21"
    q23 = question == "23"
    topics = {
        "21": "Homebrew downgrade from Python 3.7 to 3.6.5.x",
        "22": "Closing background apps on Android 5.0 Lollipop",
        "23": "Removing empty directories in a subtree",
    }
    fig = plt.figure(figsize=(11.8, {"21": 5.05, "22": 4.30, "23": 5.55}[question]))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.set_axis_off()
    xs = (.036, .163, .341, .552, .793)
    arms = {"baseline_sr": "Original SR", "evidence_sr": "Checked"}
    count = "Four" if len(data["pairs"]) == 4 else "Two"
    ax.text(xs[0], .947, f"Q{question} · {count} same-request Writer pairs", fontsize=18,
            fontweight="bold", va="center", color=INK)
    ax.text(xs[0], .887, topics[question], fontsize=10.5, color=BASE)
    ax.text(.961, .947, f"{data['contribution_pp']:+.3f} pp", ha="right", va="center",
            fontsize=19, fontweight="bold", color=CHANGED)
    ax.text(.961, .887, f"Contribution across all {data['overall_pair_count']} pairs",
            ha="right", fontsize=10, color=BASE)
    for pos, label in zip(xs, ("Model · seed", "Submission order", "Scored input tokens",
                               "SuperAnnotate score / rank", "Core facts / errors"), strict=True):
        ax.text(pos, .808, label, fontsize=10, fontweight="bold", color=INK)
    ax.hlines(.771, .032, .965, color="#b5c4d2", linewidth=.9)

    for i, row in enumerate(data["pairs"]):
        y = .727 - .117 * i
        before, after = row["before"], row["after"]
        if (q23 and row["model"] == "Qwen") or (not q23 and i == 0):
            ax.add_patch(Rectangle((.031, y - .075), .934, .108, facecolor="#eaf3f7", edgecolor="none"))
        ax.hlines(y - .075, .032, .965, color="#dbe4eb", linewidth=.75)
        ax.text(xs[0], y, row["model"], fontsize=11, weight="bold")
        ax.text(xs[0], y - .044, f"seed {row['seed']}", fontsize=9.5, color=BASE)
        order = f"{arms[row['first_arm']]} → {arms[row['second_arm']]}"
        ax.text(xs[1], y, order, fontsize=10)
        ax.text(xs[1], y - .044, f"{row['start_gap_seconds']:.3f} s apart", fontsize=9.5, color=BASE)
        for j, (label, field, diff_key) in enumerate((
            ("GPT-2", "primary_gpt2_tokens", "prefix_edits"), ("RoBERTa", "backend_tokens", "backend_edits"),
        )):
            diff = row[diff_key]
            tokens = f"{before[field]} → {after[field]}"
            changes = f"−{diff['removed_or_replaced']} / +{diff['added_or_replaced']}"
            ax.text(xs[2], y - .044 * j, f"{label}  {tokens}   ({changes})", fontsize=9.5,
                    color=[INK, BASE][j])
        ax.text(xs[3], y, f"{before['raw_score']:.6f} → {after['raw_score']:.6f}", fontsize=10)
        ranked = f"{before['rank_win_percent']:.0f}% → {after['rank_win_percent']:.0f}%"
        ax.text(xs[3], y - .044, f"{ranked}   ({row['rank_win_delta_pp']:+.0f} pp)",
                fontsize=10, color=CHANGED, fontweight="bold")
        facts = [" + ".join(k.upper() for k, v in arm["core_grades"].items() if v == "correct")
                 for arm in (before, after)]
        ax.text(xs[4], y, f"{' → '.join(facts)}", fontsize=10)
        counts = [len(arm["judgment"]["errors"]) for arm in (before, after)]
        focus_fact = "f2" if q21 else "f3"
        if q23:
            focus_fact = "f2" if row["model"] == "DeepSeek" else "f1"
        partial = ""
        if after["core_grades"][focus_fact] == "partial":
            timing = "in both" if before["core_grades"][focus_fact] == "partial" else "after"
            partial = f"  ·  {focus_fact.upper()} partial {timing}"
        ax.text(xs[4], y - .044, f"Errors {counts[0]} → {counts[1]}{partial}", fontsize=8.7, color=BASE)

    if q21:
        ax.text(xs[0], .197, "DeepSeek · seed 1729", fontsize=11, fontweight="bold")
        focus = data["pairs"][0]
        commit = focus["before"]["backend_commit_ids"][0]
        inference = "the commit provided in older documentation"
        assert inference in focus["after"]["backend_text"]
        ax.text(xs[0], .153, f"Original SR: commit {commit}", fontsize=9, color=INK)
        ax.text(.530, .153, f"Checked: {inference}", fontsize=9, color=INK)
    elif question == "22":
        membership = data["seed_membership"]
        ax.text(xs[0], .453, f"Q{question} in the {membership['total_pairs']}-pair both-seed subset: "
                f"{membership['question_pairs']} pairs", fontsize=11, fontweight="bold")
        ax.text(xs[0], .402, "Each generator needs both eligible seeds with opposite submission order.",
                fontsize=9.5, color=BASE)
        ax.text(.311, .341, "Seed 1729", fontsize=9.5, fontweight="bold")
        ax.text(.641, .341, "Seed 2718", fontsize=9.5, fontweight="bold")
        models = {p["model_id"]: p["model"] for p in data["pairs"]}
        for i, model in enumerate(sorted(membership["by_model"], key=lambda r: models[r["model"]])):
            y = .280 - .071 * i
            ax.text(xs[0], y, models[model["model"]], fontsize=10, fontweight="bold")
            for seed, left in (("1729", .311), ("2718", .641)):
                entry = model["seeds"][seed]
                if entry["eligible"]:
                    reason = f"Eligible · {arms[entry['first_arm']]} first"
                elif entry["supported_without_quote"]:
                    reason = "Fallback · support claim has no quote"
                else:
                    reason = f"Fallback · all {len(entry['deleted_points'])} points dropped"
                ax.text(left, y, reason, fontsize=9.5, color=INK if entry["eligible"] else BASE)
    else:
        gaps = data["qwen_2718_original_first"]
        row, full, kept = (gaps[key] for key in ("within_question", "full", "excluding_question"))
        ax.text(xs[0], .253, "Qwen · original SR first at seed 2718", fontsize=11, fontweight="bold")
        note = (f"Q23 order gap: {row['original_first_delta_pp']:+.0f} − ({row['checked_first_delta_pp']:+.0f})"
                f" = {row['order_gap_pp']:+.0f} pp")
        ax.text(xs[0], .212, note, fontsize=10, color=INK)
        ax.text(.430, .212, f"All {full['questions']}: {full['order_gap_sum_pp']:.0f} / {full['questions']} = "
                f"{full['mean_order_gap_pp']:+.3f} pp   →   "
                f"Without Q23: {kept['order_gap_sum_pp']:.0f} / {kept['questions']} = {kept['mean_order_gap_pp']:+.3f} pp",
                fontsize=10, fontweight="bold", color=CHANGED)
        ax.text(xs[0], .150, "DeepSeek 1729: ancestor removal may leave the subtree (original only). "
                "Qwen 2718: batched removal timing (both).", fontsize=9, color=BASE)
    ax.text(xs[0], .084, "All values run Original SR → Checked except submission order. Rank wins use 100 frozen human scores.",
            fontsize=9, color=BASE)
    fact_note = "F3 is omitted in all eight drafts." if q21 or q23 else "F2 is omitted in all four drafts."
    ax.text(xs[0], .044, f"−/+ count changed token spans. RoBERTa counts include special tokens. {fact_note}",
            fontsize=9, color=BASE)
    save(fig, f"planner-q{question}-pair-diagnostic.svg")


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
    alarm_rates()
    core_fact_changes()
    core_fact_changes_by_generator(archived["summaries_by_model"])
    planner_controls()
    planner_evidence_groups()
    planner_identical_writer_diagnostic()
    planner_identical_writer_contributions()
    planner_identical_writer_order_exclusions()
    planner_matched_order_exclusions()
    planner_matched_order_by_seed()
    planner_question_order_attribution()
    planner_q23_qwen_diagnostic()
    planner_question_text_comparison("23", "qwen")
    planner_question_text_comparison("23", "deepseek")
    planner_question_text_comparison("21", "deepseek")
    planner_question_text_comparison("21", "qwen")
    planner_writer_pair_diagnostic("21")
    planner_writer_pair_diagnostic("22")
    planner_writer_pair_diagnostic("23")
