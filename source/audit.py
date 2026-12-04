"""Join blinded LFRQA judgments after archive verification, then recompute paired results."""
import argparse
from collections import Counter, defaultdict
from itertools import product

import numpy as np

from archive import CONDITIONS, DETECTORS, NEW, ROOT, file_sha, index, load_archive, read, require
from audit_html import render_table
from workflow import atomic_json, digest


ANNOTATIONS = ROOT / "data/annotations"
OUTPUT = ROOT / "results/audit"
CONTRASTS = (("R", "D"), ("R", "S"), ("S", "D"))


def attach_annotations(questions):
    files = [ANNOTATIONS / name for name in ("01-14.json", "15-28.json", "29-40.json")]
    reviewed = index((q for source in files for q in read(source)), lambda q: q["number"])
    require(set(reviewed) == {q["number"] for q in questions}, "Annotations do not cover the 40 question numbers")
    for q in questions:
        review = reviewed[q["number"]]
        passages = {p["rank"]: p for p in q["passages"]}
        facts = index(review["facts"], lambda fact: fact["id"])
        require(facts and any(f.get("kind", "core") == "core" for f in facts.values()), q["qid"])
        for f in facts.values():
            f.setdefault("kind", "core")
            require(f["kind"] in ("core", "supplement") and bool(f["claim"]), (q["qid"], f))
            for s in f["support"]:
                passage = passages[s["rank"]]
                require(s["extent"] in ("full", "partial") and s["quote"]
                        and (s["quote"] in passage["text"] or s["quote"] in passage["title"]),
                        (q["qid"], f["id"], s))
                s["passage_id"] = passage["id"]

        require(set(review["answers"]) == {a["blind"] for a in q["answers"]}, q["qid"])
        for a in q["answers"]:
            verdict = review["answers"][a["blind"]]
            correct, partial, errors = verdict["correct"], verdict.get("partial", []), verdict["errors"]
            require(len(set(correct + partial)) == len(correct + partial)
                    and set(correct + partial) <= set(facts), (q["qid"], a["blind"]))
            require(all(isinstance(e, str) and e for e in errors + verdict.get("uncertain", [])),
                    (q["qid"], a["blind"]))
            a["judgment"] = dict(correct=correct, partial=partial,
                                 omitted=[f for f in facts if f not in correct and f not in partial],
                                 errors=errors, uncertain=verdict.get("uncertain", []))
        q["facts"] = list(facts.values())
        q["review_note"] = review.get("note", review.get("notes", ""))
    return {p.name: file_sha(p) for p in files}


def bootstrap_weights(n_questions, n_humans, replicates, rng):
    paired = rng.integers(0, n_questions, (replicates, n_questions))
    extra = rng.integers(n_questions, n_humans, (replicates, n_humans - n_questions))
    question = np.zeros((replicates, n_questions))
    human = np.zeros((replicates, n_humans))
    row = np.arange(replicates)[:, None]
    np.add.at(question, (row, paired), 1)
    np.add.at(human, (row, np.concatenate((paired, extra), axis=1)), 1)
    return question / n_questions, human / n_humans


def interval(observed, draws):
    # B3 rounds floating-point draws before evaluating percentile endpoints.
    return dict(estimate=float(observed),
                ci95=np.quantile(draws.round(14), [.025, .975]).tolist())


def detection_metrics(by_key, question_ids, calibration_rows, test_rows, design, comparison):
    rng = np.random.default_rng(design["bootstrap_seed"])
    replicates = design["bootstrap_replicates"]
    bootstrap_weights(40, 100, replicates, rng)  # B3 draws ASQA first.
    question_weight, human_weight = bootstrap_weights(40, 100, replicates, rng)
    output = {}
    for detector in DETECTORS:
        frozen = comparison["results"][detector]
        sign = frozen["sign"]
        op = frozen["domain_operating_points"]["LFRQA"]
        threshold = op["threshold"]
        calibration = np.array([sign * row["scores"][detector] for row in calibration_rows])
        human = np.array([sign * row["scores"][detector] for row in test_rows])
        require(len(calibration) == 100 and len(human) == 100 and sign in (-1, 1)
                and np.all(np.isfinite(calibration)) and np.all(np.isfinite(human)), detector)
        require(int((human > threshold).sum()) == op["test_fp"]
                and int((calibration > threshold).sum()) == op["calibration_fp"], detector)
        model_results = {}
        for model in design["models"]:
            estimates, draws = {}, {}
            for condition in CONDITIONS:
                signed = np.array([[sign * by_key[q, model, z, condition]["scores"][detector]
                                    for z in design["seeds"]] for q in question_ids])
                values = signed[..., None]
                wins = ((values > human) + 0.5 * (values == human)).mean(axis=1)
                misses = signed <= threshold
                estimates[condition] = np.array([wins.mean(), misses.mean()])
                draws[condition] = np.stack((((question_weight @ wins) * human_weight).sum(axis=1),
                                             question_weight @ misses.mean(axis=1)), axis=1)
                archived = frozen["combined40"][f"LFRQA/{model}"]["conditions"][condition]
                np.testing.assert_allclose(estimates[condition], [archived["auroc"], archived["fnr"]],
                                           rtol=0, atol=1e-12)
                require(misses.sum() == archived["misses"] and misses.size == archived["n"],
                        (detector, model, condition))
            contrasts = {}
            for arm, control in CONTRASTS:
                point = estimates[arm] - estimates[control]
                delta = draws[arm] - draws[control]
                contrasts[f"{arm}-{control}"] = {
                    "auroc": interval(point[0], delta[:, 0]),
                    "fnr": interval(point[1], delta[:, 1]),
                }
            model_results[model] = dict(
                conditions={c: dict(auroc=float(v[0]), fnr=float(v[1])) for c, v in estimates.items()},
                contrasts=contrasts,
            )
        output[detector] = dict(sign=sign, operating_point=op, models=model_results)
    return output


def verify_reproduced_intervals(design, comparison, metrics):
    path = NEW / "results/factor_effects.json"
    factors = read(path)
    require(factors["comparison_sha256"] == digest(comparison)
            and factors["design_sha256"] == digest(design), path)
    for detector, item in metrics.items():
        results = comparison["results"][detector]["combined40"]
        lfrqa = factors["results"][detector]["within_domain"]["LFRQA"]
        for model, direct in ((design["models"][0], "versus_qwen_direct"),
                              (design["models"][1], "versus_deepseek_direct")):
            r_vs_d = lfrqa[direct]["R"]
            r_vs_s = results[f"LFRQA/{model}"]["advantage"]
            checks = (("R-D", r_vs_d["auroc_drop"], r_vs_d["fnr_increase"]),
                      ("R-S", r_vs_s[0], r_vs_s[2]))
            for contrast, auc_drop, fnr_gain in checks:
                observed = item["models"][model]["contrasts"][contrast]
                for statistic, expected, direction in (("auroc", auc_drop, -1), ("fnr", fnr_gain, 1)):
                    ci = expected["ci95"] if direction == 1 else expected["ci95"][::-1]
                    np.testing.assert_allclose(
                        [observed[statistic]["estimate"], *observed[statistic]["ci95"]],
                        np.array([expected["estimate"], *ci]) * direction,
                        atol=1e-12, rtol=0,
                        err_msg=f"B3 {contrast} {detector} {model} {statistic}")
    return file_sha(path)


def pair_detectors(new, base, metrics):
    result = {}
    for detector, info in metrics.items():
        threshold = info["operating_point"]["threshold"]
        raw_before, raw_after = base["scores"][detector], new["scores"][detector]
        before, after = info["sign"] * raw_before, info["sign"] * raw_after
        result[detector] = dict(raw_before=raw_before, raw_after=raw_after,
                                signed_before=before, signed_after=after, delta=after - before,
                                threshold=threshold,
                                alarm_before=before > threshold, alarm_after=after > threshold)
    return result


def support_levels(facts):
    return {f["id"]: ("full" if any(s["extent"] == "full" for s in f["support"])
                      else "partial" if f["support"] else "none") for f in facts}


def fact_changes(q, model, seed, arm, control, by_key):
    before = by_key[q["qid"], model, seed, control]["judgment"]
    after = by_key[q["qid"], model, seed, arm]["judgment"]
    facts = {f["id"]: f for f in q["facts"]}
    levels = support_levels(q["facts"])
    added = [k for k in after["correct"] if k not in before["correct"]]
    lost = [k for k in before["correct"] if k not in after["correct"]]
    prior_errors = before["errors"]
    return dict(added=added, lost=lost,
                added_by_support={level: [k for k in added if levels[k] == level]
                                  for level in ("full", "partial", "none")},
                errors_before=prior_errors, errors_after=after["errors"],
                error_count_delta=len(after["errors"]) - len(prior_errors),
                error_free_to_error=not prior_errors and bool(after["errors"]),
                added_core=sum(facts[k]["kind"] == "core" for k in added),
                lost_core=sum(facts[k]["kind"] == "core" for k in lost))


def summarize_groups(rows):
    summary = dict(n=len(rows), added=0, lost=0, added_core=0, lost_core=0, added_full=0,
                   added_partial=0, pairs_any_gain=0, pairs_full_gain=0,
                   pairs_more_errors=0, pairs_error_free_to_error=0, error_count_delta=0)
    detector_pairs = defaultdict(list)
    for pair in rows:
        change = pair["quality"]
        summary["added"] += len(change["added"])
        summary["lost"] += len(change["lost"])
        summary["added_core"] += change["added_core"]
        summary["lost_core"] += change["lost_core"]
        summary["added_full"] += len(change["added_by_support"]["full"])
        summary["added_partial"] += len(change["added_by_support"]["partial"])
        summary["pairs_any_gain"] += bool(change["added"])
        summary["pairs_full_gain"] += bool(change["added_by_support"]["full"])
        summary["pairs_more_errors"] += change["error_count_delta"] > 0
        summary["pairs_error_free_to_error"] += change["error_free_to_error"]
        summary["error_count_delta"] += change["error_count_delta"]
        for detector, score in pair["detectors"].items():
            detector_pairs[detector].append(score)
    summary["detectors"] = {
        detector: dict(mean_signed_delta=sum(r["delta"] for r in group) / len(group),
                       alarm_to_miss=sum(r["alarm_before"] and not r["alarm_after"] for r in group),
                       miss_to_alarm=sum(not r["alarm_before"] and r["alarm_after"] for r in group))
        for detector, group in detector_pairs.items()
    }
    return summary


def analysis(design, comparison, questions, human):
    ids = [q["qid"] for q in questions]
    ai = {(q["qid"], row["model"], row["seed"], row["condition"]): row
          for q in questions for row in q["answers"]}
    require(len(ai) == 480, "Merged answer keys do not uniquely identify the 480 workflows")
    test = [human["test", qid] for qid in ids] + [
        row for (split, qid), row in human.items() if split == "test" and qid not in ids]
    calibration = [row for (split, qid), row in human.items() if split == "calibration"]
    metrics = detection_metrics(ai, ids, calibration, test, design, comparison)
    results, groups = [], defaultdict(list)
    support_summary = Counter()
    for q in questions:
        qid = q["qid"]
        gold = bool(q["gold_passage_ids"])
        levels = support_levels(q["facts"])
        for fact in q["facts"]:
            support_summary[f"facts_{fact['kind']}_{levels[fact['id']]}"] += 1
        for kind in ("core", "supplement"):
            n = sum(levels[f["id"]] == "full" and f["kind"] == kind for f in q["facts"])
            support_summary[f"questions_{kind}_full"] += n > 0
            support_summary[f"questions_{kind}_full_gold_{str(gold).lower()}"] += n > 0
        support_summary["questions_any_full"] += "full" in levels.values()
        support_summary["questions_any_full_no_gold"] += "full" in levels.values() and not gold
        support_summary["gold_questions_no_full"] += "full" not in levels.values() and gold
        for model, seed, (arm, control) in product(design["models"], design["seeds"], CONTRASTS):
            new, base = ai[qid, model, seed, arm], ai[qid, model, seed, control]
            quality = fact_changes(q, model, seed, arm, control, ai)
            pair = dict(number=q["number"], qid=qid, model=model, seed=seed,
                        contrast=f"{arm}-{control}", gold_hit=gold,
                        quality=quality, detectors=pair_detectors(new, base, metrics))
            results.append(pair)
            groups[pair["contrast"], "all"].append(pair)
            groups[pair["contrast"], "model/" + model].append(pair)
            if arm == "R":
                groups[pair["contrast"], "gold_hit" if gold else "gold_miss"].append(pair)
                groups[pair["contrast"], "full_supported_gain" if quality["added_by_support"]["full"]
                       else "no_full_supported_gain"].append(pair)
            if quality["error_free_to_error"]:
                groups[pair["contrast"], "error_free_to_error"].append(pair)
    summaries = {contrast: {group: summarize_groups(rows)
                            for (key, group), rows in groups.items() if key == contrast}
                 for contrast in (f"{a}-{b}" for a, b in CONTRASTS)}
    return metrics, results, summaries, dict(sorted(support_summary.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-only", action="store_true", help="Verify frozen evidence, texts and scores only")
    args = parser.parse_args()
    design, comparison, questions, human, verification = load_archive()
    if args.archive_only:
        print("Verified 40 questions, 480 answers, 160 R prompts and 2880 archived scores.")
        return

    verification["annotation_file_sha256"] = attach_annotations(questions)
    metrics, pairs, quality, support = analysis(design, comparison, questions, human)
    verification["factor_effects_file_sha256"] = verify_reproduced_intervals(design, comparison, metrics)
    verification.update(published_condition_metrics=72, retrieval_pairs=320,
                        published_pair_intervals=48, retrieval_score_comparisons=1920,
                        lfrqa_planning_pairs=160)
    atomic_json(OUTPUT / "archive_verification.json", verification)
    atomic_json(OUTPUT / "question_audit.json", questions)
    atomic_json(OUTPUT / "answer_pairs.json", pairs)
    summary = dict(view="primary", bootstrap_replicates=design["bootstrap_replicates"],
                   bootstrap_seed=design["bootstrap_seed"],
                   bootstrap_unit="LFRQA question, both seeds and paired human kept together",
                   support=support, paired_detection=metrics, paired_quality=quality)
    atomic_json(OUTPUT / "paired_statistics.json", summary)
    (OUTPUT / "QUESTION_AUDIT_ZH.html").write_text(render_table(questions, pairs), encoding="utf-8")
    print(f"Verified and joined {verification['answers']} judgments, {len(pairs)} paired comparisons, "
          f"{verification['published_condition_metrics']} B3 AUROC/FNR values.")


if __name__ == "__main__":
    main()
