"""Draw LFRQA Q19/Q37/Q07 from the released pair data or rebuild it locally."""
import argparse

from plot_readme import BASE, CHANGED, FIGURES, INK, Rectangle, plt, read_result, save


QUESTIONS = {"19": "macOS memory pressure", "37": "What to unit test", "07": "Mac-to-PC file transfer"}
DATA = "planner/readme_residual_q19_q37_q07.json"
FIGURE = "planner-q19-q37-q07-pair-diagnostic.svg"
ARMS = {"baseline_sr": "Original SR", "evidence_sr": "Checked"}


def target_pair(pair):
    return pair["model"] == "DeepSeek" and pair["seed"] == 2718


def rebuild():
    from archive import ROOT, file_sha, read, require
    from planner_q21_diagnostic import build
    from workflow import atomic_json

    output = ROOT / "results/controls" / DATA
    residual_path = output.with_name("readme_identical_writer_residual.json")
    residual = read(residual_path)
    question_totals = {row["question"]: row for row in residual["by_question"]}
    expected = {row["pair_id"]: row for row in residual["pair_deltas"] if row["question"] in QUESTIONS}
    seen = set()
    questions = []
    for number in QUESTIONS:
        question = build(number)
        net = 0
        for pair in question["pairs"]:
            row = expected[pair["pair_id"]]
            require(row["question"] == number and row["model"] == pair["model_id"]
                    and row["seed"] == pair["seed"] and row["first_arm"] == pair["first_arm"]
                    and row["net_rank_wins"] == pair["rank_win_delta_pp"] and row["pair_id"] not in seen, row["pair_id"])
            seen.add(row["pair_id"])
            net += row["net_rank_wins"]
        require(len(question["pairs"]) == question_totals[number]["pairs"]
                and net == question_totals[number]["net_rank_wins"], number)
        questions.append(dict(question=number, question_text=question["question_text"], facts=question["facts"],
                              net_rank_wins=net, pairs=question["pairs"]))

    decomposition_path = output.parent / "live_analysis/evidence_decomposition.json"
    all_rows = read(decomposition_path)["pairs"]
    excluded = []
    for row in all_rows:
        if row["number"] in QUESTIONS and row["pair_id"] not in seen:
            require(row["fallback"] and row["timing_group"] == "same_batch", row["pair_id"])
            excluded.append({key: row[key] for key in (
                "number", "model", "seed", "pair_id", "fallback_reason", "treatment_disposition")})
    pairs = [pair for question in questions for pair in question["pairs"]]
    ranks = [pair["rank_win_delta_pp"] for pair in pairs if target_pair(pair)]
    require(seen == expected.keys() and len(seen) == 10 and len(excluded) == 2
            and sum(question["net_rank_wins"] for question in questions) == 77
            and ranks == [15, 9], "Three-question total changed")
    atomic_json(output, dict(
        questions=questions, excluded_pairs=excluded, total_pairs=len(pairs), net_rank_wins=77,
        deepseek_2718_pairs=len(ranks), deepseek_2718_net_rank_wins=sum(ranks),
        share=sum(ranks) / 77, human_answers=residual["human_answers"], provider_calls=0, detector_runs=0,
        archive_hashes={path.relative_to(ROOT).as_posix(): file_sha(path) for path in (residual_path, decomposition_path)},
    ))


def draw():
    data = read_result(DATA)
    plt.rcParams.update({"text.color": INK, "svg.hashsalt": "b31-readme"})
    fig = plt.figure(figsize=(11.7, 10.0))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.set_axis_off()
    x = (.027, .196, .343, .558, .765)

    ax.text(x[0], .964, "Q19, Q37 and Q07 · SuperAnnotate pair audit", fontsize=20, weight="bold")
    ax.text(x[0], .930, f"DeepSeek 2718 accounts for {data['deepseek_2718_net_rank_wins']:g} of "
            f"{data['net_rank_wins']:g} net rank wins ({data['share']:.1%})", fontsize=15, weight="bold", color=CHANGED)
    ax.text(x[0], .902, "Each row is a same-batch pair with identical Writer requests and no fallback.", fontsize=11, color=BASE)
    headers = ("Model · seed", "First to start", "Scored token edits", "Score / rank wins", "Full-draft core facts")
    for pos, label in zip(x, headers, strict=True):
        ax.text(pos, .863, label, fontsize=11, weight="bold")

    def label_grade(arm):
        grades = arm["core_grades"]
        correct, partial = (", ".join(key.upper() for key, value in grades.items() if value == group) or "–"
                            for group in ("correct", "partial"))
        return f"C {correct}  /  P {partial}"

    def label_tokens(label, key, edits, before, after):
        return (f"{label} {before[key]}→{after[key]}   "
                f"−{edits['removed_or_replaced']}/+{edits['added_or_replaced']}")

    y = .827
    for group in data["questions"]:
        q = group["question"]
        ax.add_patch(Rectangle((.018, y - .010), .964, .029, facecolor="#e9eef4", edgecolor="none"))
        ax.text(x[0], y, f"Q{q}  {QUESTIONS[q]}", fontsize=11.5, weight="bold")
        for excluded in data["excluded_pairs"]:
            if excluded["number"] == q:
                ax.text(.46, y, f"DeepSeek {excluded['seed']} fell back", fontsize=10.5, color=BASE)
        ax.text(.973, y, f"{group['net_rank_wins']:+g} net wins", ha="right", fontsize=11.5, weight="bold")
        y -= .046
        for pair in group["pairs"]:
            b, a = pair["before"], pair["after"]
            focus = target_pair(pair)
            if focus:
                ax.add_patch(Rectangle((.018, y - .035), .964, .061, facecolor="#e7f3f0", edgecolor="none"))
                ax.add_patch(Rectangle((.018, y - .035), .003, .061, facecolor=CHANGED, edgecolor="none"))
            ax.text(x[0], y, f"{pair['model']} · {pair['seed']}", fontsize=11.5,
                    weight="bold" if focus else "normal")
            ax.text(x[1], y, ARMS[pair["first_arm"]], fontsize=11.5)
            ax.text(x[1], y - .019, f"{pair['start_gap_seconds']:.3f} s apart", fontsize=10.5, color=BASE)
            ax.text(x[2], y, label_tokens("GPT-2", "primary_gpt2_tokens", pair["prefix_edits"], b, a), fontsize=11)
            ax.text(x[2], y - .019, label_tokens("RoBERTa", "backend_tokens", pair["backend_edits"], b, a), fontsize=11)
            ax.text(x[3], y, f"{b['raw_score']:.6f} → {a['raw_score']:.6f}", fontsize=11)
            delta = pair['rank_win_delta_pp']
            ax.text(x[3], y - .019, f"{b['rank_win_percent']:g}% → {a['rank_win_percent']:g}%   ({delta:+g} pp)",
                    fontsize=11, weight="bold" if focus else "normal", color=CHANGED if focus else INK)
            grade_before, grade_after = label_grade(b), label_grade(a)
            if grade_before == grade_after:
                ax.text(x[4], y, "Both  " + grade_before, fontsize=11)
            else:
                ax.text(x[4], y + .008, "SR     " + grade_before, fontsize=11)
                ax.text(x[4], y - .008, "Check  " + grade_after, fontsize=11)
            errors = [len(arm["judgment"]["errors"]) for arm in (b, a)]
            uncertain = [len(arm["judgment"]["uncertain"]) for arm in (b, a)]
            status = f"Errors {errors[0]}→{errors[1]}"
            if any(uncertain):
                status += f"   Uncertain {uncertain[0]}→{uncertain[1]}"
            ax.text(x[4], y - .025, status, fontsize=10.5, color=BASE)
            ax.hlines(y - .037, .018, .982, color="#d9e1ea", linewidth=.65)
            y -= .066
        y -= .001

    ax.text(x[0], .034, "Values read Original SR → Checked. Rank wins use 100 human scores (ties count half).", fontsize=10.5, color=BASE)
    ax.text(x[0], .015, "−/+ count token deletions or additions including replacements. C = complete, P = partial. Other core facts were omitted.",
            fontsize=10.5, color=BASE)
    save(fig, FIGURE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild-data", action="store_true", help="Rebuild JSON from the complete local v31 and v3 archives.")
    args = parser.parse_args()
    if args.rebuild_data:
        rebuild()
    else:
        FIGURES.mkdir(parents=True, exist_ok=True)
        draw()
