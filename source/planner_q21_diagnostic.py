"""Rebuild Q21–Q23 README comparisons from frozen scores and local tokenizers."""
import argparse
from collections import defaultdict
from difflib import SequenceMatcher
from importlib import metadata
import json
import re

from archive import B3, BASE, NEW, ROOT, file_sha, index, load_view_tokenizer, read, require, sha, source_path
from native_backends import split_super
from planner_evidence_decomposition import BASELINE, DETECTOR, PAIRED, TREATMENT, archived_stage, pair_rows
from planner_identical_writer_audit import OUTPUT as ORDER_AUDIT, actual_order
from project import resolve_path
from r_live_analysis import frozen_specifications
from workflow import atomic_json


QUESTION = "21"
ARMS = (BASELINE, TREATMENT)
TOKENIZER_FILES = ("vocab.json", "merges.txt", "tokenizer_config.json", "special_tokens_map.json")
MODELS = {"deepseek": "DeepSeek", "qwen": "Qwen"}


def token_edits(before, after):
    edits = [dict(operation=op, before_span=[i, j], after_span=[k, l])
             for op, i, j, k, l in SequenceMatcher(None, before, after, autojunk=False).get_opcodes()
             if op != "equal"]
    removed = sum(end - start for row in edits for start, end in [row["before_span"]])
    added = sum(end - start for row in edits for start, end in [row["after_span"]])
    require(len(before) - removed == len(after) - added, "Token alignment did not reconcile")
    return dict(removed_or_replaced=removed, added_or_replaced=added, spans=edits)


def super_tokenizer(config):
    from transformers import RobertaTokenizer

    settings = config["models"][DETECTOR]
    path = resolve_path(settings["path"])
    if not (path / "vocab.json").is_file():
        path = B3 / "tokenizers" / DETECTOR
    require(all((path / name).is_file() and file_sha(path / name) == settings["sha256"][name]
                for name in TOKENIZER_FILES), "Frozen SuperAnnotate tokenizer differs")
    return RobertaTokenizer.from_pretrained(path, local_files_only=True, do_lower_case=True)


def arm_record(answer, scores, side, cap, view_tokenizer, backend_tokenizer, max_input, humans):
    from upstream.preprocessing import preprocessing_text

    full = view_tokenizer.encode(answer["text"], add_special_tokens=False)
    prefix = full[:cap]
    view = view_tokenizer.decode(prefix, clean_up_tokenization_spaces=False)
    require(view == answer["primary_text"] and sha(view) == answer["primary_sha256"]
            and len(full) == answer["full_gpt2_tokens"], answer["stage_path"])
    normalized = preprocessing_text(view)
    chunks = split_super(normalized, backend_tokenizer)
    require(chunks == [normalized], "Expected one backend chunk for each displayed answer")
    encoded = backend_tokenizer(normalized, padding=True, truncation=True, max_length=max_input,
                                return_token_type_ids=True)
    model_input = encoded["input_ids"]
    require(model_input == backend_tokenizer.encode(normalized, add_special_tokens=True), "Backend clipping changed")
    score = scores[f"signed_{side}"]
    wins, ties = int((score > humans).sum()), int((score == humans).sum())
    losses = len(humans) - wins - ties
    raw = scores[f"raw_{side}"]
    require(raw == answer["scores"][DETECTOR] and (score > scores["threshold"]) == scores[f"alarm_{side}"],
            answer["stage_path"])
    grades = answer["judgment"]
    return dict(
        arm=answer["arm"], label=answer["label"], stage_path=answer["stage_path"],
        primary_sha256=answer["primary_sha256"], text_sha256=answer["text_sha256"],
        full_gpt2_tokens=len(full), primary_gpt2_tokens=len(prefix),
        primary_gpt2_token_ids=prefix, primary_text=view,
        backend_text=normalized, backend_token_ids=model_input, backend_tokens=len(model_input),
        backend_commit_ids=re.findall(r"\b[0-9a-fA-F]{40}\b", normalized),
        raw_score=raw, signed_score=score, alarm=scores[f"alarm_{side}"],
        wins=wins, ties=ties, losses=losses, rank_win_percent=100 * (wins + .5 * ties) / len(humans),
        judgment={key: grades[key] for key in ("correct", "partial", "omitted", "errors", "uncertain")},
    )


def seed_membership(rows, eligible, blocks, design, total):
    """Explain why a displayed question is absent from the two-seed order comparison."""
    out = []
    for model in design["models"]:
        per_seed = {}
        for row in rows:
            if row["model"] != model:
                continue
            key = row["pair_id"]
            if key in eligible:
                per_seed[row["seed"]] = dict(pair_id=key, eligible=True, first_arm=eligible[key]["first_arm"])
                continue
            require(row["fallback"] and not row["writer_inputs_equal"], key)
            verifier = archived_stage(blocks[key]["stage_records"]["evidence_verifier"],
                                      "reviewer", "evidence_verifier")
            verdicts = json.loads(verifier["final_text"])["verdicts"]
            missing_citations = [v["index"] for v in verdicts if v["status"] == "supported" and not v["quotes"]]
            per_seed[row["seed"]] = dict(pair_id=key, eligible=False,
                                        disposition=row["treatment_disposition"], fallback_reason=row["fallback_reason"],
                                        supported_without_quote=missing_citations,
                                        deleted_points=row["deleted_points"], writer_stage_paths=row["writer_stage_paths"])
        require(set(per_seed) == set(design["seeds"]), (model, "Incomplete archive roster"))
        orders = [r["first_arm"] for r in per_seed.values() if r["eligible"]]
        out.append(dict(model=model, in_order_reversal_cohort=len(orders) == 2 and set(orders) == set(ARMS),
                        seeds=per_seed))
    return dict(total_pairs=2 * total, question_pairs=sum(2 for row in out if row["in_order_reversal_cohort"]),
                by_model=out)


def qwen_seed_order_gap(audit_rows, humans, question):
    """Rebuild the 2718-original-first stratum from the paired submit-order records."""
    by_question = defaultdict(dict)
    for row in audit_rows:
        if row["model"].startswith("qwen"):
            no, seed = row["number"], row["seed"]
            require(seed not in by_question[no], (no, seed))
            by_question[no][seed] = row

    def rank_delta(row):
        wins = []
        for side in ("before", "after"):
            score = row["superannotate"][f"signed_{side}"]
            wins.append(float((score > humans).sum() + .5 * (score == humans).sum()))
        return (wins[1] - wins[0]) * 100 / len(humans)

    groups = []
    for no, rows in sorted(by_question.items()):
        if set(rows) != {1729, 2718}:
            continue
        other, first = rows[1729], rows[2718]
        if (first["first_arm"], other["first_arm"]) != ARMS:
            continue
        first_delta, other_delta = rank_delta(first), rank_delta(other)
        groups.append(dict(question=no, original_first_seed=2718, checked_first_seed=1729,
                           original_first_delta_pp=first_delta, checked_first_delta_pp=other_delta,
                           order_gap_pp=first_delta - other_delta))
    withheld = next(row for row in groups if row["question"] == question)
    kept = [row for row in groups if row["question"] != question]

    def summarize(rows):
        total = sum(row["order_gap_pp"] for row in rows)
        return dict(questions=len(rows), pairs=2 * len(rows), order_gap_sum_pp=total,
                    mean_order_gap_pp=total / len(rows))

    return dict(full=summarize(groups), excluding_question=summarize(kept), within_question=withheld, groups=groups)


def build(question=QUESTION):
    snapshot, audit = read(PAIRED), read(ORDER_AUDIT)
    config, specs, hashes = frozen_specifications()
    require(hashes == snapshot["artifacts"] and specs[DETECTOR] == snapshot["detector_specifications"][DETECTOR],
            "Frozen detector configuration drift")
    design = read(NEW / "data/design.json")
    from sr_live_analysis import human_pool

    _, scores, human_hash = human_pool(design, {DETECTOR: specs[DETECTOR]})
    humans = scores[DETECTOR]
    require(human_hash == snapshot["bootstrap_design"]["human_scores_sha256"] and len(humans) == audit["humans"] == 100,
            "Frozen human score pool drift")
    view_tokenizer = load_view_tokenizer(config)
    backend = super_tokenizer(config)
    cap = config["detection"]["primary_max_gpt2_tokens"]
    detector = next(spec for spec in config["detectors"] if spec["id"] == DETECTOR)
    max_input = detector["max_input_tokens"]
    archived_rows = index((row for row in audit["pairs"] if row["number"] == question), lambda row: row["pair_id"])
    blocks = index(snapshot["generation"]["blocks"], lambda row: row["pair_id"])
    answers = index(snapshot["answers"], lambda row: (row["number"], row["label"]))
    rubric = next(row for row in snapshot["questions"] if row["number"] == question)
    core_ids = {f["id"] for f in rubric["facts"] if f["kind"] == "core"}
    pairs = []
    question_rows = [row for row in pair_rows(snapshot, specs[DETECTOR]) if row["number"] == question]
    for row in question_rows:
        pair_id = row["pair_id"]
        if row["group"] != "identical" or row["timing_group"] != "same_batch":
            continue
        order = actual_order(row, blocks[pair_id])
        archived = archived_rows[pair_id]
        require(all(order[field] == archived[field] for field in order), f"Writer order changed: {pair_id}")
        before, after = [arm_record(answers[question, row["answer_labels"][arm]], row["superannotate"],
                                   side, cap, view_tokenizer, backend, max_input, humans)
                         for arm, side in zip(ARMS, ("before", "after"), strict=True)]
        for arm in (before, after):
            arm["core_count"] = len(core_ids.intersection(arm["judgment"]["correct"]))
            arm["core_grades"] = {fact: next(key for key in ("correct", "partial", "omitted") if
                                            fact in arm["judgment"][key]) for fact in sorted(core_ids)}
            arm["submission"] = order["writer_attempts"][arm["arm"]]
        delta = after["rank_win_percent"] - before["rank_win_percent"]
        family = next(value for prefix, value in MODELS.items() if row["model"].startswith(prefix))
        pairs.append(dict(
            model=family, model_id=row["model"], seed=row["seed"], pair_id=pair_id,
            first_arm=order["first_arm"], second_arm=order["second_arm"], start_gap_seconds=order["start_gap_seconds"],
            requirements_writer_between=order["requirements_writer_between"],
            request_sha256=row["writer_request_sha256"][0], before=before, after=after,
            prefix_edits=token_edits(before["primary_gpt2_token_ids"], after["primary_gpt2_token_ids"]),
            backend_edits=token_edits(before["backend_token_ids"], after["backend_token_ids"]),
            rank_win_delta_pp=delta, contribution_pp=delta / audit["overall"]["pairs"],
        ))
    pairs.sort(key=lambda row: (row["model"], row["seed"]))
    leave_one = next(row for row in audit["leave_one_question_out"] if row["number"] == question)
    contribution = sum(row["contribution_pp"] for row in pairs)
    require(len(question_rows) == 4 and len(pairs) == len(archived_rows)
            and abs(100 * leave_one["contribution"] - contribution) < 1e-12,
            f"Q{question} pair contributions did not reconstruct the archived result")
    result = dict(
        question=question, question_text=rubric["question"], facts=rubric["facts"], pairs=pairs,
        detector=DETECTOR, frozen_alarm_threshold=specs[DETECTOR]["operating_point"]["threshold"],
        primary_cap=cap, backend_cap=max_input, human_answers=len(humans),
        overall_pair_count=audit["overall"]["pairs"], contribution_pp=contribution,
        within_question_mean_delta_pp=sum(r["rank_win_delta_pp"] for r in pairs) / len(pairs),
        contribution_fraction=leave_one["contribution"] / audit["overall"]["delta"]["estimate"],
        provider_calls=0, detector_runs=0,
        archive_hashes={source_path(p): file_sha(p)
                        for p in (PAIRED, ORDER_AUDIT, BASE / "scores.json", B3 / "config.json",
                                  B3 / "source/native_backends.py", B3 / "source/upstream/preprocessing.py")},
        backend_tokenizer_hashes={name: config["models"][DETECTOR]["sha256"][name] for name in TOKENIZER_FILES},
        local_versions={name: metadata.version(name) for name in ("transformers", "Markdown", "beautifulsoup4")},
    )
    if question == "22":
        result["seed_membership"] = seed_membership(question_rows, archived_rows, blocks, design,
                                                   audit["two_seed_order_reversal"]["question_model_groups"])
    if question == "23":
        result["qwen_2718_original_first"] = qwen_seed_order_gap(audit["pairs"], humans, question)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--question", default=QUESTION, choices=(QUESTION, "22", "23"))
    args = parser.parse_args()
    report = build(args.question)
    path = ROOT / "results/controls/planner" / f"readme_q{args.question}_pair_diagnostic.json"
    atomic_json(path, report)
    print(f"Q{args.question}: verified {len(report['pairs'])} pairs, {report['contribution_pp']:+.6f} pp over 99 pairs.")
