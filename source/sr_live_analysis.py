"""Score live SR−R once the matched, blinded LFRQA judgments are frozen."""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean, median

import numpy as np

from archive import BASE, DETECTORS, NEW, ROOT, file_sha, index, load_view_tokenizer, read, require, sha
from audit import bootstrap_weights, interval, pair_detectors
from m_live_analysis import attach_judgments, quality_change, summarize_quality
from r_live_analysis import frozen_specifications, score_primary
from workflow import atomic_json


OUTPUT = ROOT / "results/controls/sr/live_analysis"
ANNOTATIONS = tuple(ROOT / "data/annotations" / f"sr_live_{span}.json"
                    for span in ("01_10", "11_20", "21_30", "31_33", "34_40"))
R, SR = "R", "SR"
SHANGHAI = timezone(timedelta(hours=8))


def pair_key(row):
    return row["qid"], row["model"], row["seed"]


def score_views(answers, config):
    """Keep short texts eligible for the blinded quality analysis only."""
    tokenizer = load_view_tokenizer(config)
    minimum = config["detection"]["minimum_gpt2_tokens"]
    cap = config["detection"]["primary_max_gpt2_tokens"]
    for answer in answers:
        tokens = tokenizer.encode(answer["text"], add_special_tokens=False)
        answer["full_gpt2_tokens"] = len(tokens)
        if len(tokens) < minimum:
            answer.update(primary_text=None, primary_sha256=None, scores=None,
                          score_exclusion="below_primary_token_minimum")
        else:
            primary = tokenizer.decode(tokens[:cap], clean_up_tokenization_spaces=False)
            answer.update(primary_text=primary, primary_sha256=sha(primary), score_exclusion=None)
    return [a["primary_text"] for a in answers if a["score_exclusion"] is None]


def response_batch(row):
    batch = row.get("submission_batch")
    if batch is not None:
        return str(batch)
    parts = row["stage_path"].split("/")
    recovered = [part for part in parts if part.startswith("recovery") or part.startswith("repair")]
    return "+".join(recovered) or "canonical"


def paired_batches(arms, verified):
    batch_by_arm = {arm: response_batch(arms[arm]) for arm in (R, SR)}
    starts = {arm: datetime.fromisoformat(arms[arm]["attempt_started_utc"]) for arm in (R, SR)}
    date_by_arm = {arm: stamp.astimezone(SHANGHAI).date().isoformat()
                   for arm, stamp in starts.items()}
    direct_gap = abs((starts[R] - starts[SR]).total_seconds())
    planner = verified.get("planner")
    planner_batch = verified.get("planner_submission_batch")
    if isinstance(planner, dict) and planner.get("stage_path"):
        planner_batch = response_batch(planner)
        if planner.get("attempt_started_utc"):
            stamp = datetime.fromisoformat(planner["attempt_started_utc"])
            date_by_arm["planner"] = stamp.astimezone(SHANGHAI).date().isoformat()
    batches = list(batch_by_arm.values()) + ([str(planner_batch)] if planner_batch else [])
    lineage = [arms[R], arms[SR]] + ([planner] if isinstance(planner, dict) else [])
    confirmed_batches = all(row.get("submission_batch") for row in lineage)
    timed_apart = (verified.get("writer_timing") == "cross_batch" or bool(verified.get("cross_batch"))
                   or (not confirmed_batches and len(set(date_by_arm.values())) > 1))
    recovered = any(part.startswith(("recovery", "repair")) for row in lineage
                    for part in row["stage_path"].split("/"))
    if timed_apart or len(set(batches)) > 1:
        timing = "cross_batch"
    elif recovered:
        timing = "both_recovered_same_batch"
    else:
        timing = "same_batch"
    return dict(timing_group=timing, submission_batch_by_arm=batch_by_arm,
                planner_submission_batch=planner_batch, submission_date_by_stage=date_by_arm,
                writer_start_gap_seconds=direct_gap)


def assemble_pairs(questions, answers, generation, specifications):
    rubric = index(questions, lambda q: q["qid"])
    verified = index((p for p in generation["pairs"] if p["paired_usable"]), pair_key)
    grouped = defaultdict(list)
    for answer in answers:
        grouped[pair_key(answer)].append(answer)
    require(grouped.keys() == verified.keys(), "Answers differ from the verified matched roster")
    result = []
    for key, rows in sorted(grouped.items(), key=lambda item: (item[1][0]["number"], *item[0][1:])):
        qid, model, seed = key
        arms = index(rows, lambda a: a["arm"])
        require(arms.keys() == {R, SR}, (key, "Expected one R and one SR Writer answer"))
        plan = verified[key]
        disposition = plan["disposition"]
        require(disposition in ("plan_used", "invalid_plan_fallback"), (key, disposition))
        require(all(a.get("disposition", disposition) == disposition for a in rows),
                (key, "Writer dispositions differ from the verified pair"))
        question = rubric[qid]
        facts = index(question["facts"], lambda f: f["id"])
        old, new = arms[R], arms[SR]
        quality = quality_change(old["judgment"], new["judgment"], facts)
        # Counts remain meaningful even if a reviewer expressed the same error differently.
        before_errors, after_errors = quality["errors_before"], quality["errors_after"]
        quality["error_labels_added"] = [e for e in after_errors if e not in before_errors]
        quality["error_labels_removed"] = [e for e in before_errors if e not in after_errors]
        unavailable = [arm for arm in (R, SR) if arms[arm].get("scores") is None]
        result.append(dict(
            number=old["number"], qid=qid, model=model, seed=seed, disposition=disposition,
            cohort=plan.get("cohort"), answer_labels={arm: row["label"] for arm, row in arms.items()},
            retrieved_ids=plan.get("retrieved_ids"), quality=quality,
            score_excluded_arms=unavailable,
            detectors={} if unavailable else pair_detectors(new, old, specifications),
            **paired_batches(arms, plan),
        ))
    return result


def summarize(pairs):
    scoreable = [p for p in pairs if p["detectors"]]
    detectors = {}
    for name in DETECTORS:
        rows = [p["detectors"][name] for p in scoreable]
        alarms_before = sum(r["alarm_before"] for r in rows)
        alarms_after = sum(r["alarm_after"] for r in rows)
        to_alarm = sum(not r["alarm_before"] and r["alarm_after"] for r in rows)
        to_miss = sum(r["alarm_before"] and not r["alarm_after"] for r in rows)
        require(alarms_after - alarms_before == to_alarm - to_miss, name)
        n = len(rows)
        detectors[name] = dict(
            n=n, alarm_before=alarms_before, alarm_after=alarms_after,
            miss_to_alarm=to_alarm, alarm_to_miss=to_miss,
            fnr_before=(n - alarms_before) / n if n else None,
            fnr_after=(n - alarms_after) / n if n else None,
            mean_signed_delta=mean(r["delta"] for r in rows) if n else None,
            median_signed_delta=median(r["delta"] for r in rows) if n else None,
        )
    quality = [p["quality"] for p in pairs]
    fact_summary = summarize_quality(quality)
    fact_summary.update(judged_error_labels_added=sum(len(q["error_labels_added"]) for q in quality),
                        judged_error_labels_removed=sum(len(q["error_labels_removed"]) for q in quality))
    return dict(n=len(pairs), n_questions=len({p["qid"] for p in pairs}), scored_pairs=len(scoreable),
                quality=fact_summary, detectors=detectors)


def human_pool(design, specifications):
    ids = design["original_ids"]["LFRQA"] + design["new_ids"]["LFRQA"]
    require(len(ids) == len(set(ids)) == 40 and design["seeds"] == [1729, 2718], "Unexpected LFRQA roster")
    path = BASE / "scores.json"
    archive = read(path)
    require(archive["view"] == "primary", "Human reference score bundle has the wrong view")
    by_split = {split: index((r for r in archive["rows"]
                              if (r["domain"], r["model"], r["split"]) == ("LFRQA", "human", split)),
                             lambda r: r["task_id"]) for split in ("test", "calibration")}
    test, calibration = (by_split[split] for split in ("test", "calibration"))
    require(len(test) == len(calibration) == 100 and set(ids) <= test.keys(), "Unexpected human reference pool")
    human_ids = ids + [qid for qid in test if qid not in ids]
    signed = {}
    for detector, spec in specifications.items():
        signed[detector] = np.asarray([spec["sign"] * test[qid]["scores"][detector] for qid in human_ids])
        cal = [spec["sign"] * row["scores"][detector] for row in calibration.values()]
        op = spec["operating_point"]
        require(np.isfinite(signed[detector]).all() and np.isfinite(cal).all()
                and (signed[detector] > op["threshold"]).sum() == op["test_fp"]
                and sum(value > op["threshold"] for value in cal) == op["calibration_fp"], detector)
    return ids, signed, file_sha(path)


def paired_bootstrap(rows, specs, qindex, humans, question_weight, human_weight):
    """Weight by the available keys within each resampled question, with common masks."""
    valid = [p for p in rows if p["detectors"]]
    if not valid:
        return dict(pairs=0, questions=0, valid_draws=0, invalid_draws=len(question_weight), detectors={})
    matched_weight = question_weight[:, [qindex[p["qid"]] for p in valid]]
    scale = matched_weight.sum(axis=1)
    eligible = scale > 0
    matched_weight = matched_weight[eligible] / scale[eligible, None]
    human_weight = human_weight[eligible]
    values = {}
    for detector in specs:
        before = np.asarray([p["detectors"][detector]["signed_before"] for p in valid])
        after = np.asarray([p["detectors"][detector]["signed_after"] for p in valid])
        hv = humans[detector][None, :]
        before_wins = (before[:, None] > hv) + .5 * (before[:, None] == hv)
        after_wins = (after[:, None] > hv) + .5 * (after[:, None] == hv)
        threshold = specs[detector]["operating_point"]["threshold"]
        old_miss, new_miss = before <= threshold, after <= threshold
        win_delta, miss_delta = after_wins - before_wins, new_miss.astype(float) - old_miss
        auc_draw = ((matched_weight @ win_delta) * human_weight).sum(axis=1)
        fnr_draw = matched_weight @ miss_delta
        auc = interval(win_delta.mean(), auc_draw) if len(auc_draw) else None
        fnr = interval(miss_delta.mean(), fnr_draw) if len(fnr_draw) else None
        values[detector] = dict(
            auroc_R=float(before_wins.mean()), auroc_SR=float(after_wins.mean()),
            fnr_R=float(old_miss.mean()), fnr_SR=float(new_miss.mean()),
            delta_auroc=auc, delta_fnr=fnr,
        )
    n = int(eligible.sum())
    return dict(pairs=len(valid), questions=len({p["qid"] for p in valid}), valid_draws=n,
                invalid_draws=len(eligible) - n, detectors=values)


def analyses(pairs, design, specifications):
    ids, humans, human_hash = human_pool(design, specifications)
    seed, draws = design["bootstrap_seed"], design["bootstrap_replicates"]
    rng = np.random.default_rng(seed)
    bootstrap_weights(40, 100, draws, rng)  # Match the B3 order, with ASQA preceding LFRQA.
    question_weight, human_weight = bootstrap_weights(40, 100, draws, rng)
    qindex = {qid: pos for pos, qid in enumerate(ids)}
    groups = defaultdict(list)
    reasons = defaultdict(list)
    for p in pairs:
        groups[p["timing_group"], p["disposition"]].append(p)
        reasons[p["disposition"]].append(p)
    strata = {}
    for (timing, disposition), rows in sorted(groups.items()):
        model_rows = {model: [p for p in rows if p["model"] == model] for model in design["models"]}
        by_model = {model: paired_bootstrap(selected, specifications, qindex, humans,
                                            question_weight, human_weight)
                    for model, selected in model_rows.items()}
        by_cohort = defaultdict(list)
        for pair in rows:
            by_cohort[pair["cohort"] or "not_recorded"].append(pair)
        strata[f"{timing}|{disposition}"] = dict(timing_group=timing, disposition=disposition,
                                                 summary=summarize(rows), paired_bootstrap_by_model=by_model,
                                                 summaries_by_model={m: summarize(v) for m, v in model_rows.items()},
                                                 summaries_by_cohort={c: summarize(v) for c, v in sorted(by_cohort.items())})
    valid_same = groups["same_batch", "plan_used"]
    metadata = dict(replicates=draws, seed=seed, interval="unadjusted percentile 95%",
                    sampling_unit="question; equal arm and seed pairing; human answers travel with question",
                    other_test_humans=60, all_test_humans=100, all_calibration_humans=100,
                    human_scores_sha256=human_hash, unmatched_samples_included=False,
                    contrasts="SR minus R; AUROC ties count one half; shared question weights across strata")
    return dict(strata=strata, by_disposition={k: summarize(v) for k, v in sorted(reasons.items())},
                same_batch_plan_used=summarize(valid_same), bootstrap_design=metadata)


def analyze(allow_incomplete=False):
    from sr_live_archive import load_live

    require(all(p.is_file() for p in ANNOTATIONS), "Freeze all blind annotation files first")
    annotations_hash = {p.name: file_sha(p) for p in ANNOTATIONS}
    reviews = [q for p in ANNOTATIONS for q in read(p)]
    questions, answers, generation = load_live(allow_incomplete=allow_incomplete)
    design = read(NEW / "data/design.json")
    require(len(answers) > 0 and len(answers) % 2 == 0, "No complete paired answers")
    require(allow_incomplete or (len(answers) == 320 and len(questions) == 40),
            "Incomplete answer roster requires --allow-incomplete")
    attach_judgments(questions, answers, reviews)
    config, specifications, sources = frozen_specifications()
    texts = score_views(answers, config)
    scores, scorer_verification = score_primary(config, sources, texts)
    require(annotations_hash == {p.name: file_sha(p) for p in ANNOTATIONS},
            "Blind judgments changed during scoring")
    for a in answers:
        if a["score_exclusion"] is None:
            a["scores"] = {detector: result[a["primary_text"]] for detector, result in scores.items()}
    pairs = assemble_pairs(questions, answers, generation, specifications)
    result = dict(domain="LFRQA", view="primary", comparison_direction="SR minus R",
                  alarm_rule="signed score strictly exceeds frozen LFRQA threshold",
                  annotations_sha256=annotations_hash, generation=generation, artifacts=sources,
                  scorer_verification=scorer_verification, detector_specifications=specifications,
                  questions=questions, answers=answers, pairs=pairs, overall_descriptive=summarize(pairs),
                  missing_score_pairs=sum(not p["detectors"] for p in pairs),
                  analysis=analyses(pairs, design, specifications))
    name = "paired_analysis.json" if len(pairs) == 160 else "paired_analysis_incomplete.json"
    atomic_json(OUTPUT / name, result)
    print(f"Verified {len(answers)} blinded grades, {len(pairs)} complete Writer pairs "
          f"and {len(pairs) - result['missing_score_pairs']} scoreable pairs with {len(DETECTORS)} detectors.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-incomplete", action="store_true",
                        help="Analyze available matched Writer pairs after accounting for failed requests")
    analyze(allow_incomplete=parser.parse_args().allow_incomplete)


if __name__ == "__main__":
    main()
