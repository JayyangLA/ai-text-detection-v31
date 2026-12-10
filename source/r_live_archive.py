"""Verify the contemporaneous v31 R run or show one question for blind review."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json

from controls import (RESULTS, ROOT, RunStore, atomic_json, digest, file_hash, prepare,
                      read_json, read_jsonl, require, text_hash)


LIVE_ROOT = RESULTS / "live/R/fresh"
RECOVERY_ROOT = RESULTS / "recovery/live/R/fresh"
LIVE_RESULTS = RESULTS / "r_live"
REQUESTS = RESULTS / "r_requests.json"
RUBRIC = ROOT / "results/audit/question_audit.json"
ARMS = ("original", "one_passage_swap")
BLIND_LABELS = "ABCDEFGH"


def _order(seed):
    require(seed in (1729, 2718), f"Unexpected frozen seed: {seed}")
    return ARMS if seed == 1729 else ARMS[::-1]


def _run_path(live_root, pair):
    return live_root / pair["model"] / f"{pair['qid']}_{pair['seed']}"


def _identity(pair, signature, arm, payload):
    return dict(run_signature=signature, task_id=pair["qid"], split="test",
                seed=pair["seed"], branch=arm, stage="writer", request=payload,
                parent_stage_keys=[], blocked_reason=None)


def _verified_store(pair, folder):
    manifest_input = dict(mode="live", b31_control="R", analysis_mode="fresh",
                          pair_id=pair["pair_id"], payload_sha256=pair["payload_sha256"])
    store = RunStore(folder, manifest_input)
    require(read_json(folder / "manifest.json")
            == dict(signature=store.signature, inputs=manifest_input),
            f"Manifest mismatch: {folder}")
    return store


def _verified_pair(pair, folder):
    """Check stored request, returned text, and the two write-ahead submissions."""
    store = _verified_store(pair, folder)
    attempts = read_jsonl(folder / "attempts.jsonl")
    events = read_jsonl(folder / "events.jsonl")
    require([r["event"] for r in attempts] == ["attempt_started", "attempt_finished"] * 2
            and all(r["run_signature"] == store.signature and r["mode"] == "live" for r in attempts),
            f"Expected exactly two matched physical submissions: {folder}")
    timestamps = [datetime.fromisoformat(r["timestamp_utc"]) for r in attempts]
    require(timestamps == sorted(timestamps), f"Attempt journal timestamps are out of order: {folder}")
    rows, keys = [], []
    for pos, arm in enumerate(_order(pair["seed"])):
        payload = pair["payloads"][arm]
        identity = _identity(pair, store.signature, arm, payload)
        stage_key = digest(identity)
        keys.append(stage_key)
        stage = store.cache(stage_key)
        require(stage and all(stage[k] == v for k, v in identity.items())
                and stage["mode"] == "live" and stage["physical_attempts"] == 1
                and stage["status"] == "success" and stage["finish_reason"] == "stop"
                and not stage["output_truncated"] and not stage["billing_uncertain_any_attempt"]
                and stage["request_sha256"] == pair["payload_sha256"][arm],
                f"Stage mismatch or failed answer: {folder}/{arm}")
        response = stage["response"]
        choice = response["choices"][0]
        text = stage["final_text"]
        require(text.strip() and choice["message"]["content"] == text
                and choice["finish_reason"] == stage["finish_reason"]
                and stage["text_sha256"] == text_hash(text)
                and stage["returned_model"] == response["model"] == pair["model"]
                and response.get("id") == stage["request_id"]
                and response.get("usage", {}) == stage["usage"],
                f"Provider response mismatch: {folder}/{arm}")
        start, finish = attempts[pos * 2:pos * 2 + 2]
        require(start["stage_key"] == finish["stage_key"] == stage_key
                and start["attempt"] == finish["attempt"] == 1
                and start["attempt_id"] == finish["attempt_id"]
                and start["task_id"] == pair["qid"] and start["seed"] == pair["seed"]
                and start["stage"] == "writer" and start["branch"] == arm
                and not start["parent_stage_keys"] and start["request"] == payload
                and start["reserved_output_tokens"] == payload["max_tokens"]
                and finish["status"] == "success" and finish["response"] == response
                and not finish["retry_scheduled"] and not finish["billing_uncertain"],
                f"Attempt logs do not match frozen request or returned response: {folder}/{arm}")
        path = folder / "stages" / f"{stage_key}.json"
        rows.append(dict(qid=pair["qid"], arm=arm, model=pair["model"], seed=pair["seed"],
                         text=text, text_sha256=stage["text_sha256"],
                         request_sha256=stage["request_sha256"],
                         stage_path=path.relative_to(ROOT).as_posix(), stage_key=stage_key,
                         usage=stage["usage"], attempt_id=start["attempt_id"],
                         attempt_started_utc=start["timestamp_utc"],
                         attempt_finished_utc=finish["timestamp_utc"],
                         provider_request_id=stage["request_id"]))
    require({f.stem for f in (folder / "stages").glob("*.json")} == set(keys)
            and [(r["stage_key"], r["status"]) for r in events if r["event"] == "stage_terminal"]
            == [(key, "success") for key in keys], f"Unexpected cached stage set or terminal order: {folder}")
    return rows


def _verified_network_failure(pair, folder):
    """Account for a billing-uncertain attempt without treating it as an answer."""
    store = _verified_store(pair, folder)
    arm = _order(pair["seed"])[0]
    payload = pair["payloads"][arm]
    identity = _identity(pair, store.signature, arm, payload)
    key = digest(identity)
    stage = store.cache(key)
    require(stage and all(stage[k] == v for k, v in identity.items())
            and stage["mode"] == "live" and stage["physical_attempts"] == 1
            and stage["request_sha256"] == pair["payload_sha256"][arm]
            and stage["status"] == stage["error_code"] == "network_error"
            and stage["billing_uncertain_any_attempt"] and not stage["final_text"]
            and stage.get("response") is None and stage["finish_reason"] is None
            and {p.stem for p in (folder / "stages").glob("*.json")} == {key},
            f"Expected original single network error with no answer: {folder}")
    attempts = read_jsonl(folder / "attempts.jsonl")
    require([r["event"] for r in attempts] == ["attempt_started", "attempt_finished"]
            and all(r["run_signature"] == store.signature and r["mode"] == "live" for r in attempts),
            f"Expected exactly one failed submission: {folder}")
    start, finish = attempts
    require(start["stage_key"] == finish["stage_key"] == key
            and start["attempt"] == finish["attempt"] == 1
            and start["attempt_id"] == finish["attempt_id"]
            and start["task_id"] == pair["qid"] and start["seed"] == pair["seed"]
            and start["stage"] == "writer" and start["branch"] == arm
            and start["request"] == payload and not start["parent_stage_keys"]
            and start["reserved_output_tokens"] == payload["max_tokens"]
            and finish["status"] == finish["error_code"] == "network_error"
            and finish["billing_uncertain"] and finish["response"] is None
            and not finish["retry_scheduled"]
            and datetime.fromisoformat(start["timestamp_utc"])
            <= datetime.fromisoformat(finish["timestamp_utc"]),
            f"Failed attempt log does not match the original request: {folder}")
    return dict(pair_id=pair["pair_id"], arm=arm, status="network_error", billing_uncertain=True,
                stage_path=(folder / "stages" / f"{key}.json").relative_to(ROOT).as_posix(),
                stage_key=key, attempt_id=start["attempt_id"], request_sha256=stage["request_sha256"],
                attempt_started_utc=start["timestamp_utc"], attempt_finished_utc=finish["timestamp_utc"])


def _pair_with_recovery(pair, live_root, recovery_root):
    folder = _run_path(live_root, pair)
    recovery = _run_path(recovery_root, pair)
    if not (recovery / "manifest.json").is_file():
        return _verified_pair(pair, folder), None
    failure = _verified_network_failure(pair, folder)
    rows = _verified_pair(pair, recovery)
    require(datetime.fromisoformat(failure["attempt_finished_utc"])
            <= datetime.fromisoformat(rows[0]["attempt_started_utc"]),
            f"Recovery began before original attempt ended: {recovery}")
    return rows, failure


def _questions(qids):
    questions = []
    for question in read_json(RUBRIC):
        if question["qid"] not in qids:
            continue
        facts = [{key: fact[key] for key in ("id", "claim", "kind")} for fact in question["facts"]]
        require(len({f["id"] for f in facts}) == len(facts) and len(facts) > 0,
                f"Original rubric invalid: {question['qid']}")
        questions.append(dict(number=question["number"], qid=question["qid"],
                              question=question["question"], reference=question["reference"],
                              facts=facts, note=question["review_note"]))
    require(len(questions) == len(qids) and {q["qid"] for q in questions} == qids,
            "The four frozen R questions must all have original rubrics.")
    return questions


def _frozen_pairs():
    pairs = read_json(REQUESTS)
    require(pairs == prepare("R"), "Saved R requests no longer match the reconstructed frozen inputs.")
    require(len(pairs) == 16 and len({p["pair_id"] for p in pairs}) == 16,
            "Expected exactly 16 distinct frozen R pairs.")
    return pairs


def _anonymous(question, candidates):
    require(len(candidates) == len(BLIND_LABELS), f"Expected 8 anonymous responses: {question['qid']}")
    ordered = sorted(candidates, key=lambda row: digest([
        "B31-R-live-blind-v1", row["stage_key"], row["text_sha256"]]))
    return [dict(number=question["number"], label=label, **row)
            for label, row in zip(BLIND_LABELS, ordered, strict=True)]


def blind_view(number):
    """Verify one completed question and expose only the original rubric and answer text."""
    pairs = _frozen_pairs()
    question = next(q for q in _questions({p["qid"] for p in pairs}) if q["number"] == number)
    rows = [row for pair in pairs if pair["qid"] == question["qid"]
            for row in _pair_with_recovery(pair, LIVE_ROOT, RECOVERY_ROOT)[0]]
    view = {key: question[key] for key in ("number", "question", "reference", "facts", "note")}
    view["answers"] = {row["label"]: row["text"] for row in _anonymous(question, rows)}
    return view


def load_live(live_root=LIVE_ROOT, recovery_root=RECOVERY_ROOT):
    """Load verified arm-keyed answers for use after the blind judgments are fixed."""
    pairs = _frozen_pairs()
    expected_runs = {_run_path(live_root, pair) for pair in pairs}
    actual_runs = {p.parent for p in live_root.glob("*/*/manifest.json")}
    require(actual_runs == expected_runs,
            f"Expected 16 contemporaneous run archives; found {len(actual_runs)} at {live_root}")
    recovered_runs = {p.parent for p in recovery_root.glob("*/*/manifest.json")}
    require(len(recovered_runs) <= 1
            and recovered_runs <= {_run_path(recovery_root, pair) for pair in pairs},
            f"Expected at most one recovery archive for a frozen pair: {recovery_root}")
    qids = {pair["qid"] for pair in pairs}
    require(len(qids) == 4, "Expected exactly 4 frozen questions.")
    questions = _questions(qids)
    by_question = defaultdict(list)
    pair_records, failed_attempts = [], []
    started, finished, usages = [], [], Counter()
    for pair in pairs:
        rows, failure = _pair_with_recovery(pair, live_root, recovery_root)
        if failure:
            failed_attempts.append(failure)
            started.append(failure["attempt_started_utc"])
            finished.append(failure["attempt_finished_utc"])
        by_question[pair["qid"]].extend(rows)
        for row in rows:
            started.append(row["attempt_started_utc"])
            finished.append(row["attempt_finished_utc"])
            usages.update({k: v for k, v in row["usage"].items()
                           if k in ("prompt_tokens", "completion_tokens", "total_tokens")})
        pair_records.append(dict(
            pair_id=pair["pair_id"], qid=pair["qid"], model=pair["model"], seed=pair["seed"],
            submission_order=[row["arm"] for row in rows], rank=pair["rank"],
            recovered_pair=bool(failure),
            prompt_ids=pair["prompt_ids"], alternate_source_id=pair["alternate_source_id"],
            original_passage_sha256=pair["original_text_sha256"],
            replacement_passage_sha256=pair["alternate_text_sha256"],
            submissions=[{k: v for k, v in row.items() if k != "text"} for row in rows]))
    answers = [row for q in questions for row in _anonymous(q, by_question[q["qid"]])]
    require(len(answers) == len({r["attempt_id"] for r in answers}) == 32
            and len({r["stage_key"] for r in answers}) == len(answers),
            "Expected 32 unique Writer stage keys and attempt IDs.")
    provider_ids = [r["provider_request_id"] for r in answers if r["provider_request_id"]]
    require(len(set(provider_ids)) == len(provider_ids), "Provider request IDs must be unique when present.")
    all_attempt_ids = {r["attempt_id"] for r in answers + failed_attempts}
    require(len(failed_attempts) == len(recovered_runs)
            and len(all_attempt_ids) == len(started) == 32 + len(failed_attempts),
            "Submission accounting must equal the 32 answers and recorded failed attempts.")
    verification = dict(questions=len(questions), request_pairs=len(pairs), writer_answers=len(answers),
                        physical_submissions=len(started), provider_request_ids=len(provider_ids),
                        successful_submissions=len(answers), failed_submissions=len(failed_attempts),
                        failed_attempts=failed_attempts,
                        first_attempt_utc=min(started), last_response_utc=max(finished),
                        usage=dict(usages), requests_sha256=file_hash(REQUESTS),
                        original_rubric_sha256=file_hash(RUBRIC), pairs=pair_records)
    return questions, answers, verification


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--view", choices=("01", "24", "25", "32"), metavar="NUMBER",
                      help="print only the question, original rubric, and eight blinded texts")
    mode.add_argument("--verify", action="store_true", help="write the live request and archive verification")
    args = parser.parse_args()
    if args.view:
        print(json.dumps(blind_view(args.view), ensure_ascii=False, indent=2))
        return
    _, _, verification = load_live()
    atomic_json(LIVE_RESULTS / "generation_verification.json", verification)
    print(f"Verified {verification['questions']} questions, {verification['request_pairs']} pairs, "
          f"{verification['successful_submissions']} answers, and "
          f"{verification['physical_submissions']} physical Writer requests.")


if __name__ == "__main__":
    main()
