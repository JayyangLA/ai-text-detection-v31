"""Recompute the SuperAnnotate AUROC split after dropping LFRQA Q21–Q23."""
from datetime import datetime
from itertools import product

import numpy as np

from archive import BASE, NEW, ROOT, file_sha, read, require, source_path, archived_path
from audit import bootstrap_weights, interval
from planner_identical_writer_audit import DETECTOR, ORDERS, OUTPUT as AUDIT, PAIRED, score_comparisons
from sr_live_analysis import human_pool
from workflow import atomic_json


EXCLUDED = ("21", "22", "23")
OUTPUT = ROOT / "results/controls/planner/readme_identical_writer_residual.json"


def analyze():
    archived = read(AUDIT)
    paths = archived["archive_hashes"]
    require(all(file_sha(archived_path(path)) == digest for path, digest in paths.items()),
            "Frozen archive hashes changed")
    snapshot = read(PAIRED)
    design = read(NEW / "data/design.json")
    ids, pool, human_hash = human_pool(design, {DETECTOR: snapshot["detector_specifications"][DETECTOR]})
    require(human_hash == snapshot["bootstrap_design"]["human_scores_sha256"], "Human score pool changed")
    old = next(row for row in archived["concentration"] if row["excluded"] == list(EXCLUDED))
    rows = [row for row in archived["pairs"] if row["number"] not in EXCLUDED]
    require(len(archived["pairs"]) == 99 and len(rows) == old["remaining_pairs"] == 89
            and len({row["pair_id"] for row in rows}) == 89, "Unexpected pair roster")
    for row in rows:
        order = sorted(ORDERS, key=lambda arm: datetime.fromisoformat(row["writer_attempts"][arm]["attempt_started_utc"]))
        require(row["timing_group"] == "same_batch" and row["writer_inputs_equal"] and not row["fallback"]
                and tuple(order) == (row["first_arm"], row["second_arm"]), row["pair_id"])

    humans = pool[DETECTOR]
    before, after = score_comparisons(rows, humans)
    require(all(np.allclose(scores.mean(axis=1) / 2,
                            [row["superannotate"][f"human_pool_rank_win_{side}"] for row in rows],
                            atol=1e-12, rtol=0)
                for scores, side in ((before, "before"), (after, "after"))), "Archived rank wins changed")
    seed, replicates = archived["bootstrap_seed"], archived["bootstrap_replicates"]
    require((seed, replicates) == (design["bootstrap_seed"], design["bootstrap_replicates"]), "Bootstrap design changed")
    rng = np.random.default_rng(seed)
    bootstrap_weights(len(ids), len(humans), replicates, rng)  # Skip the ASQA draws, as in B3.
    question_weight, human_weight = bootstrap_weights(len(ids), len(humans), replicates, rng)
    qindex = {qid: i for i, qid in enumerate(ids)}
    qids = [qindex[row["qid"]] for row in rows]
    pair_weight = question_weight[:, qids]
    change = (after - before) / 2
    wins = change.sum(axis=1)
    weighted = (human_weight @ change.T) * pair_weight
    overall_weight = pair_weight.sum(axis=1)
    require(np.all(overall_weight > 0), "Bootstrap draw contains no remaining pair")

    numbers, models, seeds, first = (np.asarray([row[key] for row in rows])
                                     for key in ("number", "model", "seed", "first_arm"))

    def stats(mask):
        count = int(mask.sum())
        total = float(wins[mask].sum())
        weight = pair_weight[:, mask].sum(axis=1)
        numerator = weighted[:, mask].sum(axis=1)
        good = weight > 0
        return dict(pairs=count, questions=int(len(set(numbers[mask]))), net_rank_wins=total,
                    delta_auroc_pp=interval(total / count, 100 * numerator[good] / weight[good]),
                    contribution_pp=interval(total / len(rows), 100 * numerator / overall_weight),
                    valid_delta_draws=int(good.sum()))

    overall = stats(np.ones(len(rows), dtype=bool))
    reproduced = overall["delta_auroc_pp"]
    require(np.allclose([reproduced["estimate"], *reproduced["ci95"]],
                        [100 * old["interval"]["estimate"], *(100 * np.asarray(old["interval"]["ci95"]))],
                        atol=1e-10, rtol=0) and overall["net_rank_wins"] == 117, "Residual result did not reproduce")
    by_cell = [dict(model=model, seed=trial_seed, first_arm=arm,
                    **stats((models == model) & (seeds == trial_seed) & (first == arm)))
               for model, trial_seed, arm in product(design["models"], design["seeds"], ORDERS)]
    require(sum(cell["pairs"] for cell in by_cell) == len(rows)
            and sum(cell["net_rank_wins"] for cell in by_cell) == overall["net_rank_wins"], "Split did not reconcile")
    by_order = {arm: stats(first == arm) for arm in ORDERS}
    for arm, summary in by_order.items():
        prior = old["by_order"][arm]["delta"]
        delta = summary["delta_auroc_pp"]
        require(np.allclose([delta["estimate"], *delta["ci95"]],
                            [100 * prior["estimate"], *(100 * np.asarray(prior["ci95"]))], atol=1e-10, rtol=0), arm)
    by_question = [dict(question=q, **stats(numbers == q), remaining=stats(numbers != q)) for q in sorted(set(numbers))]
    ranked = sorted(by_question, key=lambda row: (-row["net_rank_wins"], row["question"]))
    cumulative = []
    for count in (1, 2, 3, 5):
        removed = [row["question"] for row in ranked[:count]]
        mask = np.isin(numbers, removed)
        cumulative.append(dict(excluded=removed, removed=stats(mask), remaining=stats(~mask)))
    return dict(
        detector=DETECTOR, view=archived["view"], delta_direction=archived["delta_direction"],
        initial_exclusions=EXCLUDED, bootstrap_seed=seed, bootstrap_replicates=replicates, human_answers=len(humans),
        contribution_denominator="All remaining pairs, with the denominator resampled jointly for intervals",
        overall=overall, by_model={m: stats(models == m) for m in design["models"]},
        by_seed={str(s): stats(seeds == s) for s in design["seeds"]}, by_order=by_order, by_cell=by_cell,
        by_question=by_question, cumulative_exclusions=cumulative,
        pair_deltas=[dict(pair_id=row["pair_id"], question=row["number"], model=row["model"], seed=row["seed"],
                          first_arm=row["first_arm"], net_rank_wins=float(value)) for row, value in zip(rows, wins, strict=True)],
        source_hashes={source_path(path): file_sha(path) for path in (AUDIT, BASE / "scores.json")},
        provider_calls=0, detector_runs=0,
    )


if __name__ == "__main__":
    result = analyze()
    atomic_json(OUTPUT, result)
    delta = result["overall"]["delta_auroc_pp"]["estimate"]
    print(f"{result['overall']['pairs']} pairs after exclusions; SuperAnnotate ΔAUROC {delta:+.3f} pp.")
