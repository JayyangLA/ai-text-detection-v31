"""Compare paired, blinded M revisions with the frozen six-detector primary view."""
import argparse
from collections import defaultdict
from datetime import datetime
from statistics import mean, median
from string import ascii_uppercase

from archive import DETECTORS, ROOT, file_sha, index, load_view_tokenizer, primary_view, read, require, sha
from audit import pair_detectors
from r_live_analysis import ANCHOR_TOLERANCE, frozen_specifications, score_primary
from workflow import atomic_json


OUTPUT = ROOT / "results/controls/m_live"
CANONICAL_SNAPSHOT = OUTPUT / "paired_analysis_incomplete.json"
ARCHIVED_AUDIT = ROOT / "results/audit/question_audit.json"
ANNOTATIONS = tuple(ROOT / "data/annotations" / f"m_live_{numbers}.json"
                    for numbers in ("01_10", "11_20", "21_29", "30_34", "35_40"))
NORMAL, EMPTY = "feedback", "empty_feedback"
SUBMISSION_PREFIXES = {
    "canonical": "results/controls/live/M/fresh/",
    "recovery": "results/controls/recovery/live/M/fresh/",
    "recovery_2": "results/controls/recovery_2/live/M/fresh/",
}


def attach_judgments(questions, answers, reviews):
    rubric = index(questions, lambda q: q["number"])
    annotations = index(reviews, lambda q: q["number"])
    labels = index(answers, lambda a: (a["number"], a["label"]))
    require(rubric.keys() == annotations.keys() == {number for number, _ in labels},
            "Missing, duplicate or extra question judgments")
    for number, question in rubric.items():
        fact_ids = set(index(question["facts"], lambda f: f["id"]))
        answers_by_label = annotations[number]["answers"]
        expected = {label for n, label in labels if n == number}
        require(expected == answers_by_label.keys() and expected <= set(ascii_uppercase[:8])
                and len(expected) in (2, 4, 6, 8), f"Incomplete answers for question {number}")
        for label, review in answers_by_label.items():
            target = labels[number, label]
            require(target["qid"] == question["qid"] and sha(target["text"]) == target["text_sha256"],
                    (number, label, "Full text does not match the verified archive"))
            correct, partial = review["correct"], review["partial"]
            covered = correct + partial
            require(len(covered) == len(set(covered)) and set(covered) <= fact_ids,
                    (number, label, "Unknown or repeated fact identifier"))
            errors, uncertain = review["errors"], review["uncertain"]
            require(all(isinstance(item, str) and item.strip() for item in errors + uncertain)
                    and len(errors) == len(set(errors)), (number, label, "Invalid review notes"))
            target["judgment"] = dict(correct=correct, partial=partial,
                                      omitted=[f["id"] for f in question["facts"] if f["id"] not in covered],
                                      errors=errors, uncertain=uncertain)


def quality_change(before, after, facts):
    added = [k for k in after["correct"] if k not in before["correct"]]
    lost = [k for k in before["correct"] if k not in after["correct"]]
    return dict(added=added, lost=lost,
                added_core=sum(facts[k]["kind"] == "core" for k in added),
                lost_core=sum(facts[k]["kind"] == "core" for k in lost),
                correct_before=before["correct"], correct_after=after["correct"],
                partial_before=before["partial"], partial_after=after["partial"],
                omitted_before=before["omitted"], omitted_after=after["omitted"],
                errors_before=before["errors"], errors_after=after["errors"],
                error_count_delta=len(after["errors"]) - len(before["errors"]),
                uncertain_before=before["uncertain"], uncertain_after=after["uncertain"])


def archived_drafts():
    return index(
        (dict(answer, qid=q["qid"]) for q in read(ARCHIVED_AUDIT) for answer in q["answers"]
         if answer["condition"] == "D"),
        lambda row: (row["qid"], row["model"], row["seed"]),
    )


def submission_batch(row):
    for name, prefix in SUBMISSION_PREFIXES.items():
        if row["stage_path"].startswith(prefix):
            return name
    raise ValueError(f"Unexpected verified stage path: {row['stage_path']}")


def assemble_pairs(questions, answers, generation, specifications, drafts):
    rubric = index(questions, lambda q: q["number"])
    verified_pairs = index((p for p in generation["pairs"] if p["paired_usable"]),
                           lambda p: (p["qid"], p["model"], p["seed"]))
    grouped = defaultdict(list)
    for answer in answers:
        grouped[answer["number"], answer["model"], answer["seed"]].append(answer)
    require(len(grouped) == len(verified_pairs) == generation["complete_pairs"],
            "Result does not cover every verified usable pair")
    pairs = []
    for (number, model, seed), rows in sorted(grouped.items()):
        arms = index(rows, lambda a: a["arm"])
        require(arms.keys() == {NORMAL, EMPTY}, (number, model, seed, "Two distinct arms required"))
        normal, empty = arms[NORMAL], arms[EMPTY]
        question = rubric[number]
        qid = question["qid"]
        key = qid, model, seed
        verified = verified_pairs[key]
        facts = index(question["facts"], lambda f: f["id"])
        draft = drafts[key]
        require(draft["text_sha256"] == verified["draft_sha256"] and verified["accepted_issue_count"] > 0,
                (key, "Archived draft or informative review mismatch"))
        quality = quality_change(empty["judgment"], normal["judgment"], facts)
        changes_from_draft = {arm: quality_change(draft["judgment"], row["judgment"], facts)
                              for arm, row in arms.items()}
        response_batches = {arm: submission_batch(row) for arm, row in arms.items()}
        batches = set(response_batches.values())
        batch = "+".join(name for name in SUBMISSION_PREFIXES if name in batches)
        started = [datetime.fromisoformat(row["attempt_started_utc"]) for row in arms.values()]
        gap = (max(started) - min(started)).total_seconds()
        require((len(quality["correct_after"]) - len(quality["correct_before"])) ==
                len(quality["added"]) - len(quality["lost"]), (key, "Incorrect fact count delta"))
        pairs.append(dict(number=number, qid=qid, model=model, seed=seed,
                          revision_labels={arm: row["label"] for arm, row in arms.items()},
                          submission_batch=batch, submission_batch_by_arm=response_batches,
                          submission_gap_seconds=gap,
                          accepted_issue_count=verified["accepted_issue_count"],
                          draft_sha256=verified["draft_sha256"], archived_draft_path=draft["path"],
                          quality=quality, quality_against_archived_draft=changes_from_draft,
                          detectors=pair_detectors(normal, empty, specifications)))
    return pairs


def summarize_quality(quality):
    return dict(
        correct_before=sum(len(q["correct_before"]) for q in quality),
        correct_after=sum(len(q["correct_after"]) for q in quality),
        added=sum(len(q["added"]) for q in quality), lost=sum(len(q["lost"]) for q in quality),
        added_core=sum(q["added_core"] for q in quality), lost_core=sum(q["lost_core"] for q in quality),
        pairs_with_gain=sum(bool(q["added"]) for q in quality),
        pairs_with_loss=sum(bool(q["lost"]) for q in quality),
        errors_before=sum(len(q["errors_before"]) for q in quality),
        errors_after=sum(len(q["errors_after"]) for q in quality),
        pairs_error_free_to_error=sum(not q["errors_before"] and bool(q["errors_after"]) for q in quality),
        pairs_error_to_error_free=sum(bool(q["errors_before"]) and not q["errors_after"] for q in quality),
        pairs_with_more_errors=sum(q["error_count_delta"] > 0 for q in quality),
        pairs_with_fewer_errors=sum(q["error_count_delta"] < 0 for q in quality),
    )


def summarize(pairs):
    require(pairs, "Cannot summarize zero eligible pairs")
    detector_summary = {}
    for detector in DETECTORS:
        rows = [pair["detectors"][detector] for pair in pairs]
        old = sum(row["alarm_before"] for row in rows)
        new = sum(row["alarm_after"] for row in rows)
        to_alarm = sum(not row["alarm_before"] and row["alarm_after"] for row in rows)
        to_miss = sum(row["alarm_before"] and not row["alarm_after"] for row in rows)
        require(new - old == to_alarm - to_miss, detector)
        detector_summary[detector] = dict(alarm_before=old, alarm_after=new,
                                          miss_before=len(rows) - old, miss_after=len(rows) - new,
                                          miss_to_alarm=to_alarm, alarm_to_miss=to_miss,
                                          mean_signed_delta=mean(row["delta"] for row in rows),
                                          median_signed_delta=median(row["delta"] for row in rows))
    return dict(n=len(pairs), quality=summarize_quality([p["quality"] for p in pairs]),
                quality_against_archived_draft={
                    arm: summarize_quality([p["quality_against_archived_draft"][arm] for p in pairs])
                    for arm in (EMPTY, NORMAL)
                }, detectors=detector_summary)


def summarize_by(items, key):
    groups = defaultdict(list)
    for item in items:
        groups[item[key]].append(item)
    return {name: summarize(rows) for name, rows in sorted(groups.items())}


def retain_canonical_scores(answers, specifications, sources):
    if all(submission_batch(answer) == "canonical" for answer in answers):
        return None
    groups = defaultdict(list)
    for answer in answers:
        groups[answer["qid"], answer["model"], answer["seed"]].append(answer)

    snapshot = read(CANONICAL_SNAPSHOT)
    require(snapshot["detector_specifications"] == specifications and snapshot["artifacts"] == sources,
            "Canonical snapshot was created with different frozen scoring inputs")
    key = lambda a: (a["qid"], a["model"], a["seed"], a["arm"])
    original_rows = index(snapshot["answers"], key)
    canonical_rows = index(
        (answer for rows in groups.values() if all(submission_batch(a) == "canonical" for a in rows)
         for answer in rows), key,
    )
    require(original_rows.keys() == canonical_rows.keys() and len(canonical_rows) == 114,
            "Canonical answers do not match the frozen 57-pair snapshot")
    identity_fields = ("number", "label", "stage_path", "stage_key", "attempt_id", "request_sha256",
                       "text_sha256", "primary_sha256", "judgment")
    differences = []
    for identity, row in canonical_rows.items():
        prior = original_rows[identity]
        require(all(row[field] == prior[field] for field in identity_fields)
                and sha(prior["text"]) == prior["text_sha256"]
                and sha(prior["primary_text"]) == prior["primary_sha256"],
                (identity, "Canonical answer, scoring view or annotation changed"))
        for detector, settings in specifications.items():
            retained = prior["scores"][detector]
            rescored = row["scores"][detector]
            distance = abs(retained - rescored)
            threshold = settings["operating_point"]["threshold"]
            sign = settings["sign"]
            require(distance < ANCHOR_TOLERANCE and (sign * retained > threshold) == (sign * rescored > threshold),
                    (identity, detector, retained, rescored, "Canonical score or threshold check failed"))
            if distance:
                differences.append(dict(qid=row["qid"], number=row["number"], model=row["model"],
                                        seed=row["seed"], arm=row["arm"], detector=detector,
                                        retained_raw_score=retained, full_rescored_raw_score=rescored,
                                        absolute_delta=distance, threshold=threshold))
            row["scores"][detector] = retained
    return dict(snapshot=CANONICAL_SNAPSHOT.relative_to(ROOT).as_posix(),
                snapshot_sha256=file_sha(CANONICAL_SNAPSHOT), answers=len(canonical_rows),
                scores=len(canonical_rows) * len(specifications), tolerance=ANCHOR_TOLERANCE,
                alarm_disagreements=0, nonzero_raw_score_differences=differences)


def analyze(allow_incomplete=False, *, canonical_only=False):
    from m_live_archive import load_live

    paths = (tuple(p.parent / "m_live_initial" / p.name for p in ANNOTATIONS)
             if canonical_only else ANNOTATIONS)
    require(all(path.is_file() for path in paths), "Freeze all blind judgments before scoring")
    annotations_hash = {p.name: file_sha(p) for p in paths}
    reviews = [record for path in paths for record in read(path)]
    questions, answers, generation = load_live(allow_incomplete=allow_incomplete or canonical_only,
                                              canonical_only=canonical_only)
    require(generation["request_pairs"] == 69 and generation["questions"] == 34,
            "The frozen roster must have 69 pairs over 34 questions")
    require(len(questions) == generation["paired_questions"] and len(answers) == 2 * generation["complete_pairs"],
            "Usable answers do not match the verified roster")
    attach_judgments(questions, answers, reviews)
    config, specifications, sources = frozen_specifications()
    tokenizer = load_view_tokenizer(config)
    for answer in answers:
        view, tokens = primary_view(tokenizer, config, answer["text"])
        answer.update(primary_text=view, primary_sha256=sha(view), full_gpt2_tokens=tokens)
    scores, scorer_verification = score_primary(config, sources, [a["primary_text"] for a in answers])
    require(annotations_hash == {p.name: file_sha(p) for p in paths},
            "Blind judgments changed during scoring")
    for answer in answers:
        answer["scores"] = {detector: values[answer["primary_text"]]
                            for detector, values in scores.items()}
    canonical_recheck = retain_canonical_scores(answers, specifications, sources)
    if canonical_recheck is not None:
        scorer_verification["canonical_recheck"] = canonical_recheck
    pairs = assemble_pairs(questions, answers, generation, specifications, archived_drafts())
    result = dict(domain="LFRQA", view="primary", comparison_direction="feedback minus empty_feedback",
                  observations="pairs selected by at least one validated archived content suggestion",
                  alarm_rule="signed score strictly exceeds frozen LFRQA threshold",
                  annotations_sha256=annotations_hash, archived_audit_sha256=file_sha(ARCHIVED_AUDIT),
                  generation=generation, artifacts=sources, scorer_verification=scorer_verification,
                  detector_specifications=specifications, questions=questions, answers=answers, pairs=pairs,
                  total=summarize(pairs), by_question=summarize_by(pairs, "number"),
                  by_model=summarize_by(pairs, "model"),
                  by_submission_batch=summarize_by(pairs, "submission_batch"))
    if generation["complete_pairs"] == 69:
        output = OUTPUT / "paired_analysis.json"
    elif canonical_recheck is not None:
        output = OUTPUT / "paired_analysis_partial_recovery.json"
    else:
        output = CANONICAL_SNAPSHOT
    atomic_json(output, result)
    print(f"Verified {len(answers)} revisions and {len(pairs)} comparisons across six detectors.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-incomplete", action="store_true",
                        help="Score only complete pairs and record the verified incomplete roster")
    parser.add_argument("--canonical-only", action="store_true",
                        help="Replay the original batch with its frozen original annotations")
    args = parser.parse_args()
    analyze(allow_incomplete=args.allow_incomplete, canonical_only=args.canonical_only)


if __name__ == "__main__":
    main()
