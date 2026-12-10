"""Verify paired v31 M generation and expose question-level blind review."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json

from controls import (RESULTS, ROOT, RunStore, atomic_json, digest, file_hash, prepare,
                      read_json, read_jsonl, require, text_hash)


LIVE_ROOT = RESULTS / "live/M/fresh"
RECOVERY_ROOT = RESULTS / "recovery/live/M/fresh"
SECOND_RECOVERY_ROOT = RESULTS / "recovery_2/live/M/fresh"
LIVE_RESULTS = RESULTS / "m_live"
REQUESTS = RESULTS / "m_requests.json"
RUBRIC = ROOT / "results/audit/question_audit.json"
ARMS = ("feedback", "empty_feedback")
BLIND_LABELS = "ABCDEFGH"


def arms_in_order(pair):
    require(pair["seed"] in (1729, 2718), f"Unexpected frozen seed: {pair['seed']}")
    return ARMS if pair["seed"] == 1729 else ARMS[::-1]


def pair_path(root, pair):
    return root / pair["model"] / f"{pair['qid']}_{pair['seed']}"


def frozen_pairs():
    pairs = read_json(REQUESTS)
    require(pairs == prepare("M"), "Frozen M requests differ from reconstructed inputs.")
    informative = [p for p in pairs if p["informative"]]
    require(len(pairs) == 160 and len({p["pair_id"] for p in pairs}) == 160
            and len(informative) == 69 and len({p["qid"] for p in informative}) == 34
            and sum(p["accepted_issue_count"] for p in informative) == 108
            and all(tuple(p["payloads"]) == ARMS for p in pairs),
            "Expected 69 nonempty-feedback pairs across 34 frozen questions.")
    return informative


def original_questions(pairs):
    qids = {pair["qid"] for pair in pairs}
    questions = []
    for q in read_json(RUBRIC):
        if q["qid"] not in qids:
            continue
        facts = [{key: fact[key] for key in ("id", "claim", "kind")} for fact in q["facts"]]
        require(facts and len(facts) == len({f["id"] for f in facts}), f"Invalid rubric: {q['qid']}")
        questions.append({key: q[key] for key in ("number", "qid", "question", "reference")}
                         | dict(facts=facts, note=q["review_note"]))
    require(len(questions) == len(qids) and {q["qid"] for q in questions} == qids,
            "Every M question must have an original rubric.")
    return questions


def _identity(pair, signature, arm):
    return dict(run_signature=signature, task_id=pair["qid"], split="test",
                seed=pair["seed"], branch=arm, stage="revision", request=pair["payloads"][arm],
                parent_stage_keys=[], blocked_reason=None)


def verify_run(pair, folder):
    """Check all physical attempts in one settled journal, including any failures."""
    manifest = dict(mode="live", b31_control="M", analysis_mode="fresh",
                    pair_id=pair["pair_id"], payload_sha256=pair["payload_sha256"])
    store = RunStore(folder, manifest)
    require(read_json(folder / "manifest.json") == dict(signature=store.signature, inputs=manifest),
            f"Manifest mismatch: {folder}")
    attempts = read_jsonl(folder / "attempts.jsonl")
    require(len(attempts) in (2, 4)
            and [r["event"] for r in attempts] == ["attempt_started", "attempt_finished"] * (len(attempts) // 2)
            and all(r["run_signature"] == store.signature and r["mode"] == "live" for r in attempts),
            f"Expected one or two fully journaled submissions: {folder}")
    stamps = [datetime.fromisoformat(e["timestamp_utc"]) for e in attempts]
    require(stamps == sorted(stamps), f"Attempt timestamps are out of order: {folder}")
    observed_arms = tuple(a["branch"] for a in attempts[::2])
    require(observed_arms == tuple(a for a in arms_in_order(pair) if a in observed_arms),
            f"Repeated or out-of-order arm: {folder}")
    rows, expected_terminals = [], []
    for start, finish in zip(attempts[::2], attempts[1::2], strict=True):
        arm = start["branch"]
        identity = _identity(pair, store.signature, arm)
        stage_key = digest(identity)
        stage = store.cache(stage_key)
        require(stage and all(stage[k] == v for k, v in identity.items())
                and stage["mode"] == "live" and stage["physical_attempts"] == 1
                and stage["request_sha256"] == pair["payload_sha256"][arm],
                f"Stage identity mismatch: {folder}/{arm}")
        require(start["stage_key"] == finish["stage_key"] == stage_key
                and start["attempt"] == finish["attempt"] == 1
                and start["attempt_id"] == finish["attempt_id"]
                and start["task_id"] == pair["qid"] and start["seed"] == pair["seed"]
                and start["stage"] == "revision" and start["request"] == identity["request"]
                and not start["parent_stage_keys"] and not finish["retry_scheduled"]
                and start["reserved_output_tokens"] == identity["request"]["max_tokens"]
                and finish["status"] == stage["status"]
                and finish.get("response") == stage.get("response")
                and finish["billing_uncertain"] == stage["billing_uncertain_any_attempt"],
                f"Attempt log does not match stage: {folder}/{arm}")
        path = folder / "stages" / f"{stage_key}.json"
        row = dict(pair_id=pair["pair_id"], qid=pair["qid"], arm=arm,
                   model=pair["model"], seed=pair["seed"], status=stage["status"],
                   stage_path=path.relative_to(ROOT).as_posix(), stage_key=stage_key,
                   request_sha256=stage["request_sha256"], attempt_id=start["attempt_id"],
                   attempt_started_utc=start["timestamp_utc"], attempt_finished_utc=finish["timestamp_utc"],
                   billing_uncertain=finish["billing_uncertain"], finish_reason=stage.get("finish_reason"))
        complete = (stage["status"] == "success" and stage.get("finish_reason") == "stop"
                    and not stage["output_truncated"] and not row["billing_uncertain"])
        row["usable_answer"] = complete
        if complete:
            response = stage["response"]
            choice = response["choices"][0]
            require(stage["final_text"].strip() and choice["message"]["content"] == stage["final_text"]
                    and choice["finish_reason"] == "stop"
                    and stage["text_sha256"] == text_hash(stage["final_text"])
                    and stage["returned_model"] == response["model"] == pair["model"]
                    and response.get("id") == stage["request_id"]
                    and response.get("usage", {}) == stage["usage"],
                    f"Provider response mismatch: {folder}/{arm}")
            row.update(text=stage["final_text"], text_sha256=stage["text_sha256"],
                       provider_request_id=stage["request_id"], usage=stage["usage"])
        else:
            row.update(error_code=stage.get("error_code"), http_status=stage.get("http_status"))
        rows.append(row)
        expected_terminals.append((stage_key, stage["status"]))
    events = read_jsonl(folder / "events.jsonl")
    terminal_events = [(r["stage_key"], r["status"]) for r in events if r["event"] == "stage_terminal"]
    journaled_stages = {key for key, _ in expected_terminals}
    require({p.stem for p in (folder / "stages").glob("*.json")} == journaled_stages
            and terminal_events == expected_terminals,
            f"Stage set or terminal event order does not match attempts: {folder}")
    return rows


def verified_pair(pair, live_root, recovery_root, second_root=None):
    folder = pair_path(live_root, pair)
    base = verify_run(pair, folder)
    require(tuple(r["arm"] for r in base) == arms_in_order(pair)[:len(base)],
            f"Original journal must begin with the assigned first arm: {folder}")
    rows = list(base)
    previous = base
    for root in (recovery_root, second_root):
        if root is None:
            continue
        recovery = pair_path(root, pair)
        recovered = verify_run(pair, recovery) if (recovery / "manifest.json").is_file() else []
        if recovered:
            require({r["arm"] for r in recovered} <= {r["arm"] for r in previous if not r["usable_answer"]}
                    and datetime.fromisoformat(rows[-1]["attempt_finished_utc"])
                    <= datetime.fromisoformat(recovered[0]["attempt_started_utc"]),
                    f"Recovery repeats an arm without a preceding failed submission: {recovery}")
        rows.extend(recovered)
        previous = recovered
    usable = {r["arm"]: r for r in rows if r["usable_answer"]}
    require(len(usable) == sum(r["usable_answer"] for r in rows),
            f"Duplicate successful arms: {pair['pair_id']}")
    complete = [usable[arm] for arm in arms_in_order(pair) if arm in usable]
    return (complete if len(complete) == 2 else []), rows


def _anonymous(question, expected, rows):
    # Derive labels for all expected arms before dropping any incomplete pairs.
    # A successful repair preserves the already graded labels of unaffected pairs.
    slots = [(pair["pair_id"], arm) for pair in expected for arm in ARMS]
    require(0 < len(slots) <= len(BLIND_LABELS), f"Invalid answer slots: {question['qid']}")
    ordered = sorted(slots, key=lambda slot: digest(["B31-M-live-blind-v1", *slot]))
    labels = dict(zip(ordered, BLIND_LABELS[:len(ordered)], strict=True))
    return sorted((dict(number=question["number"], label=labels[row["pair_id"], row["arm"]], **row)
                   for row in rows), key=lambda row: row["label"])


def _settled(pair, root):
    folder = pair_path(root, pair)
    return ((folder / "attempts.jsonl").is_file()
            and not any((pair_path(candidate, pair) / "run.lock").exists()
                        for candidate in (root, RECOVERY_ROOT, SECOND_RECOVERY_ROOT)))


def _expected_for(questions, pairs):
    groups = defaultdict(list)
    for pair in pairs:
        groups[pair["qid"]].append(pair)
    return [(q, groups[q["qid"]]) for q in questions]


def _blind_view(question, expected, allow_incomplete=False):
    require(all(_settled(p, LIVE_ROOT) for p in expected),
            f"Question {question['number']} has not finished submission.")
    verified = [verified_pair(pair, LIVE_ROOT, RECOVERY_ROOT, SECOND_RECOVERY_ROOT) for pair in expected]
    usable = [row for complete, _ in verified for row in complete]
    require(usable and (allow_incomplete or len(usable) == 2 * len(expected)),
            f"Question {question['number']} has an unfinished answer pair.")
    view = {key: question[key] for key in ("number", "question", "reference", "facts", "note")}
    view["answers"] = {row["label"]: row["text"] for row in _anonymous(question, expected, usable)}
    return view


def load_live(live_root=LIVE_ROOT, recovery_root=RECOVERY_ROOT, allow_incomplete=False, second_root=None,
              *, canonical_only=False):
    """Verify the complete batch before linking frozen grades to arm identities."""
    pairs = frozen_pairs()
    expected_paths = {pair_path(live_root, pair) for pair in pairs}
    actual_paths = {p.parent for p in live_root.glob("*/*/manifest.json")}
    if canonical_only:
        recovery_root, second_root = None, None
    elif second_root is None and live_root == LIVE_ROOT:
        second_root = SECOND_RECOVERY_ROOT
    recovery_roots = [root for root in (recovery_root, second_root) if root is not None]
    require(actual_paths == expected_paths and all({p.parent for p in root.glob("*/*/manifest.json")}
            <= {pair_path(root, pair) for pair in pairs} for root in recovery_roots),
            f"Expected 69 canonical pair journals, found {len(actual_paths)}: {live_root}")
    questions = original_questions(pairs)
    by_question = defaultdict(list)
    pair_records, attempts, not_completed = [], [], []
    canonical_submissions = 0
    recovery_rounds = Counter()
    for pair in pairs:
        complete, journal = verified_pair(pair, live_root, recovery_root, second_root)
        attempts.extend(journal)
        for r in journal:
            location = ROOT / r["stage_path"]
            if location.is_relative_to(live_root):
                canonical_submissions += 1
            else:
                round_index = next(i for i, root in enumerate(recovery_roots, 1) if location.is_relative_to(root))
                recovery_rounds[str(round_index)] += 1
        if not complete:
            not_completed.append(pair["pair_id"])
        by_question[pair["qid"]].extend(complete)
        pair_records.append({key: pair[key] for key in (
            "pair_id", "qid", "model", "seed", "cohort", "accepted_issue_count", "draft_source", "draft_sha256",
            "archive_review_stage", "source_evidence_ids", "payload_sha256")}
            | dict(submission_order=[r["arm"] for r in journal], paired_usable=bool(complete),
                   submissions=[{k: v for k, v in row.items() if k != "text"} for row in journal]))
    if not allow_incomplete:
        require(canonical_submissions == 138 and not not_completed,
                f"Expected 138 original submissions and 69 complete pairs, found "
                f"{canonical_submissions} original submissions and {len(not_completed)} incomplete pairs.")
    answered_questions = [q for q in questions if by_question[q["qid"]]]
    answers = [row for q, expected in _expected_for(answered_questions, pairs)
               for row in _anonymous(q, expected, by_question[q["qid"]])]
    require(len(answers) == 2 * (len(pairs) - len(not_completed))
            and len({r["stage_key"] for r in answers}) == len(answers)
            and len({r["attempt_id"] for r in attempts}) == len(attempts),
            "Duplicate generation identity or mismatched roster.")
    successful = [r for r in attempts if r["usable_answer"]]
    failures = [r for r in attempts if not r["usable_answer"]]
    provider_ids = [r["provider_request_id"] for r in successful if r["provider_request_id"]]
    require(len(provider_ids) == len(set(provider_ids)), "Repeated provider request ID.")
    usage = Counter()
    for row in successful:
        usage.update({k: v for k, v in row["usage"].items() if k in (
            "prompt_tokens", "completion_tokens", "total_tokens")})
    verification = dict(questions=len(questions), paired_questions=len(answered_questions),
                        request_pairs=len(pairs), complete_pairs=len(pairs) - len(not_completed),
                        revision_answers=len(answers), accepted_issues=sum(p["accepted_issue_count"] for p in pairs),
                        physical_submissions=len(attempts), canonical_submissions=canonical_submissions,
                        recovery_submissions=sum(recovery_rounds.values()),
                        recovery_round_submissions=dict(recovery_rounds), successful_submissions=len(successful),
                        failed_submissions=len(failures), unpaired_successes=len(successful) - len(answers),
                        provider_request_ids=len(provider_ids), incomplete_pairs=not_completed,
                        failed_attempts=failures,
                        first_attempt_utc=min(r["attempt_started_utc"] for r in attempts),
                        last_response_utc=max(r["attempt_finished_utc"] for r in attempts), usage=dict(usage),
                        requests_sha256=file_hash(REQUESTS), original_rubric_sha256=file_hash(RUBRIC),
                        pairs=pair_records)
    return answered_questions, answers, verification


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--view", nargs="+", metavar="NUMBER", help="only print facts and anonymous revisions")
    mode.add_argument("--ready", action="store_true", help="list question numbers ready for blind grading")
    mode.add_argument("--verify", action="store_true", help="write frozen input and generation checks")
    parser.add_argument("--allow-incomplete", action="store_true", help="exclude incomplete pairs after accounting for them")
    parser.add_argument("--canonical-only", action="store_true", help="verify the original submission batch only")
    args = parser.parse_args()
    if args.canonical_only and not args.verify:
        parser.error("--canonical-only requires --verify")
    if args.view or args.ready:
        pairs = frozen_pairs()
        questions = original_questions(pairs)
        grouped = {q["number"]: (q, expected) for q, expected in _expected_for(questions, pairs)}
        if args.ready:
            ready = []
            for q, expected in grouped.values():
                if all(_settled(p, LIVE_ROOT) for p in expected):
                    verified = [verified_pair(pair, LIVE_ROOT, RECOVERY_ROOT, SECOND_RECOVERY_ROOT)[0]
                                for pair in expected]
                    if all(verified) or (args.allow_incomplete and any(verified)):
                        ready.append(q["number"])
            print(" ".join(ready))
            return
        numbers = [n.zfill(2) for n in args.view]
        require(set(numbers) <= set(grouped), "Question number has no informative archived M pair.")
        views = [_blind_view(*grouped[n], args.allow_incomplete) for n in numbers]
        print(json.dumps(views[0] if len(views) == 1 else views, ensure_ascii=False, indent=2))
        return
    _, _, verification = load_live(allow_incomplete=args.allow_incomplete or args.canonical_only,
                                   canonical_only=args.canonical_only)
    filename = "generation_verification_initial.json" if args.canonical_only else "generation_verification.json"
    atomic_json(LIVE_RESULTS / filename, verification)
    print(f"Verified {verification['complete_pairs']} of {verification['request_pairs']} M pairs, "
          f"{verification['revision_answers']} paired answers, and "
          f"{verification['physical_submissions']} physical submissions.")


if __name__ == "__main__":
    main()
