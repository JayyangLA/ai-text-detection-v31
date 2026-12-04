"""Score the contemporaneous R substitution pairs after blind annotations are frozen."""
import argparse
import math
from statistics import mean, median
import sys

from archive import (B3, DETECTORS, NEW, OLD, ROOT, file_sha, index, load_config,
                     load_view_tokenizer, primary_view, read, require, sha)
from audit import pair_detectors
from native_backends import make_backend
from project import registry
from workflow import atomic_json, digest


OUTPUT = ROOT / "results/controls/r_live"
ANNOTATIONS = (ROOT / "data/annotations/r_live_01_24.json",
               ROOT / "data/annotations/r_live_25_32.json")
# Original rubric IDs supported by the replacement and specified before live judgments.
TARGET_FACTS = {"01": ("f3",), "24": ("f1", "f2"), "25": ("f1", "f2"), "32": ("f1", "f2")}
ORIGINAL, REPLACEMENT = "original", "one_passage_swap"
ANCHOR_TOLERANCE = 1e-5


def frozen_specifications():
    config_path = B3 / "config.json"
    scorer_path = B3 / "source/native_backends.py"
    comparison_path = NEW / "results/comparison.json"
    config, comparison = load_config(), read(comparison_path)
    require(digest(read(NEW / "data/design.json")) == comparison["design_sha256"], comparison_path)
    require(config["analysis"]["primary_view"] == "primary"
            and config["analysis"]["primary_direction_rule"] == "b21_frozen_compatible"
            and config["detection"]["primary_max_gpt2_tokens"] == 128, config_path)
    require(set(comparison["results"]) == set(DETECTORS), comparison_path)
    sources = dict(config_sha256=file_sha(config_path), scorer_sha256=file_sha(scorer_path),
                   comparison_sha256=file_sha(comparison_path),
                   mage_scorer_sha256=file_sha(OLD / "source/score.py"))
    specifications = {}
    for detector in DETECTORS:
        info = comparison["results"][detector]
        operating_point = info["domain_operating_points"]["LFRQA"]
        require(info["sign"] in (-1, 1) and math.isfinite(operating_point["threshold"]),
                (detector, operating_point))
        specifications[detector] = dict(sign=info["sign"], operating_point=operating_point)
    return config, specifications, sources


def archived_anchors(sources):
    scores_path = B3 / "runs/test20_two_seeds/scores.json"
    mage_path = B3 / "analysis/mage_test20/scores.json"
    scores, mage = read(scores_path), read(mage_path)
    require(mage["input_payload_sha256"] == scores["payload_sha256"], mage_path)
    asqa = next(row["views"]["primary"] for row in scores["rows"]
                if row["split"] == "test" and row["condition"] == "D")
    asqa_text = asqa["observed_text"]
    require(sha(asqa_text) == asqa["text_sha256"], scores_path)
    asqa_raw = dict(asqa["scores"], mage=mage["predictions"][asqa["text_sha256"]]["machine_probability"])

    # The same frozen LFRQA R answer must match all six archived primary views.
    design = read(NEW / "data/design.json")
    qid = design["original_ids"]["LFRQA"][0]
    model, seed = design["models"][0], design["seeds"][0]
    lfrqa_raw, lfrqa_text = {}, None
    for detector in DETECTORS:
        path = OLD / "results/scores" / f"{detector}.json"
        bundle = read(path)
        require(bundle["detector"] == detector and bundle["config_sha256"] == sources["config_sha256"]
                and bundle["scorer_sha256"] == sources["scorer_sha256"], path)
        matches = [row for row in bundle["rows"]
                   if (row["domain"], row["task_id"], row["model"], row["seed"], row["condition"])
                   == ("LFRQA", qid, model, seed, "R")]
        require(len(matches) == 1, path)
        record = matches[0]
        anchor_view = record["primary_text"]
        require(sha(anchor_view) == record["primary_sha256"]
                and (lfrqa_text is None or anchor_view == lfrqa_text), path)
        lfrqa_text = anchor_view
        lfrqa_raw[detector] = record["score"]

    return (("B3_ASQA_D_anchor", asqa_text, asqa_raw),
            ("B3_LFRQA_R_anchor", lfrqa_text, lfrqa_raw)), mage["weight_sha256"]


def local_mage(config, texts, weights_sha):
    # Reuse the archival scorer including the local checkpoint and batch shape.
    location = str(OLD / "source")
    sys.path.insert(0, location)
    try:
        from score import mage_scores
    finally:
        sys.path.remove(location)
    return mage_scores(config, texts, weights_sha)


def score_primary(config, sources, primary_texts=()):
    anchors, mage_weights_sha256 = archived_anchors(sources)
    texts = list(dict.fromkeys([text for _, text, _ in anchors] + list(primary_texts)))
    b3_registry = registry(config)
    require(set(b3_registry) | {"mage"} == set(DETECTORS), "B3 detector registry mismatch")
    verification, results = {}, {}
    for name in DETECTORS:
        if name == "mage":
            scores = local_mage(config, texts, mage_weights_sha256)
        else:
            detector = make_backend(b3_registry[name], config)
            try:
                scores = {text: detector.score(text)["score"] for text in texts}
            finally:
                detector.close()
        require(set(scores) == set(texts) and all(math.isfinite(value) for value in scores.values()),
                (name, "Missing or non-finite raw scores"))
        checks = []
        for label, text, raw in anchors:
            observed = scores[text]
            distance = abs(observed - raw[name])
            require(distance < ANCHOR_TOLERANCE, (name, label, observed, raw[name]))
            checks.append(dict(anchor=label, primary_sha256=sha(text), archived=raw[name],
                               reproduced=observed, absolute_delta=distance))
        verification[name] = checks
        results[name] = scores
        print(f"{name}: verified {len(checks)} frozen anchors, scored {len(primary_texts)} live rows",
              flush=True)
    return results, dict(anchor_tolerance=ANCHOR_TOLERANCE, detector_anchors=verification,
                         mage_weights_sha256=mage_weights_sha256)


def attach_judgments(questions, answers, rows):
    rubric = index(questions, lambda q: q["number"])
    reviews = index(rows, lambda q: q["number"])
    require(reviews.keys() == rubric.keys() == TARGET_FACTS.keys(), "Expected four complete question judgments")
    by_label = index(answers, lambda a: (a["number"], a["label"]))
    require(set(by_label) == {(number, label) for number in TARGET_FACTS for label in "ABCDEFGH"},
            "Expected 32 distinct live answer labels")
    for number, q in rubric.items():
        facts = index(q["facts"], lambda f: f["id"])
        require(set(TARGET_FACTS[number]) <= set(facts), (number, "Treatment facts must come from the original rubric"))
        annotated = reviews[number]["answers"]
        require(set(annotated) == set("ABCDEFGH"), (number, "Incomplete question judgments"))
        for label, row in annotated.items():
            target = by_label[number, label]
            require(target["qid"] == q["qid"] and sha(target["text"]) == target["text_sha256"],
                    (number, label, "Answer text/hash mismatch"))
            correct, partial = row["correct"], row.get("partial", [])
            require(len(set(correct + partial)) == len(correct + partial)
                    and set(correct + partial) <= set(facts), (number, label, "Unknown or repeated fact"))
            errors, uncertain = row.get("errors", []), row.get("uncertain", [])
            require(all(isinstance(x, str) and x.strip() for x in errors + uncertain),
                    (number, label, "Error and uncertain entries must be text"))
            target["judgment"] = dict(correct=correct, partial=partial,
                                      omitted=[k for k in facts if k not in correct and k not in partial],
                                      errors=errors, uncertain=uncertain)


def quality_change(before, after, facts, targets):
    added = [fact for fact in after["correct"] if fact not in before["correct"]]
    lost = [fact for fact in before["correct"] if fact not in after["correct"]]
    return dict(added=added, lost=lost, added_core=sum(facts[k]["kind"] == "core" for k in added),
                lost_core=sum(facts[k]["kind"] == "core" for k in lost),
                target_before=[k for k in targets if k in before["correct"]],
                target_after=[k for k in targets if k in after["correct"]],
                target_added=[k for k in targets if k in added], target_lost=[k for k in targets if k in lost],
                partial_before=before["partial"], partial_after=after["partial"],
                omitted_before=before["omitted"], omitted_after=after["omitted"],
                errors_before=before["errors"], errors_after=after["errors"],
                error_count_delta=len(after["errors"]) - len(before["errors"]),
                uncertain_before=before["uncertain"], uncertain_after=after["uncertain"])


def assemble_pairs(questions, answers, specifications):
    rubric = index(questions, lambda q: q["number"])
    grouped = {}
    for answer in answers:
        group = grouped.setdefault((answer["number"], answer["model"], answer["seed"]), [])
        group.append(answer)
    require(len(grouped) == 16, "Expected 16 paired question, model and seed keys")
    pairs = []
    for (number, model, seed), rows in sorted(grouped.items()):
        arms = index(rows, lambda a: a["arm"])
        require(set(arms) == {ORIGINAL, REPLACEMENT}, (number, model, seed))
        original, replacement = arms[ORIGINAL], arms[REPLACEMENT]
        q = rubric[number]
        facts = {row["id"]: row for row in q["facts"]}
        comparisons = pair_detectors(replacement, original, specifications)
        pairs.append(dict(number=number, qid=q["qid"], model=model, seed=seed,
                          original_label=original["label"], replacement_label=replacement["label"],
                          quality=quality_change(original["judgment"], replacement["judgment"], facts,
                                                 TARGET_FACTS[number]),
                          detectors=comparisons))
    return pairs


def summarize(pairs):
    quality = [p["quality"] for p in pairs]
    facts = dict(
        added=sum(len(q["added"]) for q in quality), lost=sum(len(q["lost"]) for q in quality),
        added_core=sum(q["added_core"] for q in quality), lost_core=sum(q["lost_core"] for q in quality),
        pairs_with_gain=sum(bool(q["added"]) for q in quality),
        pairs_with_loss=sum(bool(q["lost"]) for q in quality),
        target_before=sum(len(q["target_before"]) for q in quality),
        target_after=sum(len(q["target_after"]) for q in quality),
        target_added=sum(len(q["target_added"]) for q in quality),
        target_lost=sum(len(q["target_lost"]) for q in quality),
        total_errors_original=sum(len(q["errors_before"]) for q in quality),
        total_errors_replacement=sum(len(q["errors_after"]) for q in quality),
        pairs_error_free_to_error=sum(not q["errors_before"] and bool(q["errors_after"]) for q in quality),
        pairs_error_to_error_free=sum(bool(q["errors_before"]) and not q["errors_after"] for q in quality))
    detector_summary = {}
    for detector in DETECTORS:
        rows = [p["detectors"][detector] for p in pairs]
        alarm_before = sum(score["alarm_before"] for score in rows)
        alarm_after = sum(score["alarm_after"] for score in rows)
        to_alarm = sum(not score["alarm_before"] and score["alarm_after"] for score in rows)
        to_miss = sum(score["alarm_before"] and not score["alarm_after"] for score in rows)
        require(alarm_after - alarm_before == to_alarm - to_miss, detector)
        detector_summary[detector] = dict(
            alarm_before=alarm_before, alarm_after=alarm_after,
            miss_before=len(rows) - alarm_before, miss_after=len(rows) - alarm_after,
            miss_to_alarm=to_alarm, alarm_to_miss=to_miss,
            mean_signed_delta=mean(row["delta"] for row in rows),
            median_signed_delta=median(row["delta"] for row in rows))
    return dict(n=len(pairs), quality=facts, detectors=detector_summary)


def analyze(config, specifications, sources):
    from r_live_archive import load_live

    require(all(path.is_file() for path in ANNOTATIONS), "Finish and freeze the blind judgments before scoring.")
    annotations_hash = {p.name: file_sha(p) for p in ANNOTATIONS}
    reviews = [q for path in ANNOTATIONS for q in read(path)]
    questions, answers, generation = load_live()
    attach_judgments(questions, answers, reviews)
    tokenizer = load_view_tokenizer(config)
    texts = []
    for answer in answers:
        primary, tokens = primary_view(tokenizer, config, answer["text"])
        answer.update(primary_text=primary, primary_sha256=sha(primary), full_gpt2_tokens=tokens)
        texts.append(primary)
    scores, scorer_verification = score_primary(config, sources, texts)
    require(annotations_hash == {p.name: file_sha(p) for p in ANNOTATIONS},
            "Blind annotations changed during scoring")
    for answer in answers:
        answer["scores"] = {d: values[answer["primary_text"]] for d, values in scores.items()}
    pairs = assemble_pairs(questions, answers, specifications)
    result = dict(
        domain="LFRQA", view="primary", comparison_direction="one_passage_swap minus original",
        alarm_rule="signed score strictly exceeds frozen LFRQA threshold",
        observations="descriptive fixed four-question pilot",
        annotations_sha256=annotations_hash, generation=generation, artifacts=sources,
        scorer_verification=scorer_verification, detector_specifications=specifications,
        target_facts=TARGET_FACTS, questions=questions, answers=answers, pairs=pairs, total=summarize(pairs),
        by_question={q["number"]: summarize([p for p in pairs if p["number"] == q["number"]])
                     for q in questions})
    atomic_json(OUTPUT / "paired_analysis.json", result)
    print(f"Verified {len(answers)} answers and {len(pairs)} paired changes across six detectors.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--anchors-only", action="store_true", help="Check frozen B3 anchors without live inputs")
    args = parser.parse_args()
    config, specifications, sources = frozen_specifications()
    if args.anchors_only:
        _, verification = score_primary(config, sources)
        atomic_json(OUTPUT / "scorer_preflight.json", dict(artifacts=sources, **verification))
    else:
        analyze(config, specifications, sources)


if __name__ == "__main__":
    main()
