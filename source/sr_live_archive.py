"""Verify the v31 LFRQA SR−R live archive and expose blind question views."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json

from controls import (
    ROOT, RunStore, atomic_json, digest, file_hash, load_protocol, read_json,
    read_jsonl, require, text_hash,
)
from sr_control import AUDIT, OUTPUT, collect, frozen_writer_pair
from sr_live_run import BATCH_LOG, LIVE_ROOT, manifest_input, run_path, writers_in_order

LIVE_RESULTS = OUTPUT / "live_analysis"
REQUESTS = OUTPUT / "requests.json"
ARMS = ("R", "SR")
LABELS = "ABCDEFGH"


def frozen_pairs():
    pairs = read_json(REQUESTS)
    regenerated, _ = collect()
    require(pairs == regenerated, "SR request snapshot differs from the frozen archives")
    return pairs


def question_groups(pairs):
    groups = defaultdict(list)
    for pair in pairs:
        groups[pair["qid"]].append(pair)
    rubric = {}
    for row in read_json(AUDIT):
        qid = row["qid"]
        require(qid not in rubric and len(groups[qid]) == 4, f"Invalid SR question roster: {qid}")
        rubric[qid] = dict(
            number=row["number"], qid=qid, question=row["question"], reference=row["reference"],
            facts=[{k: fact[k] for k in ("id", "claim", "kind")} for fact in row["facts"]],
            note=row["review_note"], passages=row["passages"],
        )
    require(len(rubric) == 40 and rubric.keys() == groups.keys(), "Unexpected SR rubric roster")
    return [(q, groups[qid]) for qid, q in rubric.items()]


def stage_identity(pair, signature, arm, role, request, *, parents=(), blocked=None):
    return dict(
        run_signature=signature, task_id=pair["qid"], split="test",
        seed=pair["seed"], branch=arm, stage=role, request=request,
        parent_stage_keys=list(parents), blocked_reason=blocked,
    )


def verified_stage(store, identity):
    key = digest(identity)
    stage = store.cache(key)
    require(stage is not None and all(stage[k] == v for k, v in identity.items())
            and stage["physical_attempts"] in (0, 1) and stage["mode"] == "live",
            f"Missing or inconsistent terminal stage: {store.path}/{key}")
    return stage


def verified_attempt(store, pair, stage, start, finish):
    request = stage["request"]
    require(start["stage_key"] == finish["stage_key"] == stage["stage_key"]
            and start["attempt"] == finish["attempt"] == 1
            and start["attempt_id"] == finish["attempt_id"]
            and start["task_id"] == pair["qid"] and start["seed"] == pair["seed"]
            and start["stage"] == stage["stage"] and start["branch"] == stage["branch"]
            and start["request"] == request and start["reserved_output_tokens"] == request["max_tokens"]
            and start["parent_stage_keys"] == stage["parent_stage_keys"]
            and not finish["retry_scheduled"] and finish["status"] == stage["status"]
            and finish.get("response") == stage.get("response")
            and finish["billing_uncertain"] == stage["billing_uncertain_any_attempt"],
            f"Attempt log does not bind to its stage: {store.path}/{stage['stage_key']}")
    row = dict(
        pair_id=pair["key"], qid=pair["qid"], arm=stage["branch"], role=stage["stage"],
        model=pair["model"], seed=pair["seed"], status=stage["status"],
        stage_path=(store.path / "stages" / (stage["stage_key"] + ".json")).relative_to(ROOT).as_posix(),
        stage_key=stage["stage_key"], request_sha256=stage["request_sha256"],
        attempt_id=start["attempt_id"], attempt_started_utc=start["timestamp_utc"],
        attempt_finished_utc=finish["timestamp_utc"], billing_uncertain=finish["billing_uncertain"],
        finish_reason=stage.get("finish_reason"),
    )
    usable = (stage["status"] == "success" and stage["finish_reason"] == "stop"
              and not stage["output_truncated"] and not row["billing_uncertain"])
    if stage["status"] == "success":
        response = stage["response"]
        choice = response["choices"][0]
        require(stage["final_text"].strip() and choice["message"]["content"] == stage["final_text"]
                and choice["finish_reason"] == stage["finish_reason"]
                and text_hash(stage["final_text"]) == stage["text_sha256"]
                and stage["returned_model"] == response["model"] == pair["model"]
                and response.get("id") == stage["request_id"] and response.get("usage", {}) == stage["usage"],
                f"Provider response differs from terminal stage: {store.path}/{stage['stage_key']}")
        row.update(text_sha256=stage["text_sha256"], provider_request_id=stage["request_id"],
                   usage=stage["usage"])
    row["usable_answer"] = usable and stage["stage"] == "writer"
    if row["usable_answer"]:
        row["text"] = stage["final_text"]
    if stage["status"] != "success":
        row.update(error_code=stage.get("error_code"), http_status=stage.get("http_status"))
    return row


def verify_pair(pair, q, folder):
    """Rebuild R and SR from the exact Planner result, then bind attempts and answers."""
    manifest = manifest_input(pair)
    store = RunStore(folder, manifest)
    require(read_json(folder / "manifest.json") == dict(signature=store.signature, inputs=manifest),
            f"Manifest differs from frozen requests: {folder}")
    planner = verified_stage(store, stage_identity(
        pair, store.signature, "SR", "planner", pair["sr_planner_request"],
    ))
    protocol = load_protocol()
    protocol["model"]["id"] = pair["model"]
    gated = frozen_writer_pair(protocol, q["question"], q["passages"], pair["seed"],
                               pair["r_writer_request"], planner)
    disposition = gated["disposition"]
    r_writer = verified_stage(store, stage_identity(
        pair, store.signature, "R", "writer", pair["r_writer_request"],
    ))
    failure = disposition == "planner_failed"
    sr_writer = verified_stage(store, stage_identity(
        pair, store.signature, "SR", "writer", gated["payload"], parents=(planner["stage_key"],),
        blocked="planner_failed" if failure else None,
    ))
    if failure:
        require(sr_writer["status"] == "upstream_failure" and sr_writer["physical_attempts"] == 0,
                f"SR Writer was not blocked after Planner failure: {folder}")
    else:
        validation = folder / "validations" / f"{planner['stage_key']}.plan.json"
        require(read_json(validation) == dict(
            kind="plan", stage_key=planner["stage_key"], run_signature=store.signature,
            result=gated["validation"]), f"Planner validation archive mismatch: {folder}")
    named = {"planner": planner, "R": r_writer, "SR": sr_writer}
    stages = [planner, *(named[arm] for arm in writers_in_order(pair["seed"]))]
    expected_keys = {stage["stage_key"] for stage in stages}
    events = read_jsonl(folder / "events.jsonl")
    terminals = [(r["stage_key"], r["status"]) for r in events if r["event"] == "stage_terminal"]
    require({p.stem for p in (folder / "stages").glob("*.json")} == expected_keys
            and terminals == [(stage["stage_key"], stage["status"]) for stage in stages],
            f"Stage set/order differs from expected Planner and two Writers: {folder}")
    submitted = [stage for stage in stages if stage["physical_attempts"]]
    attempts_path = folder / "attempts.jsonl"
    attempts = read_jsonl(attempts_path) if attempts_path.is_file() else []
    require([r["event"] for r in attempts] == ["attempt_started", "attempt_finished"] * len(submitted)
            and all(r["run_signature"] == store.signature and r["mode"] == "live" for r in attempts),
            f"Missing or unpaired attempt journal entries: {folder}")
    stamps = [datetime.fromisoformat(r["timestamp_utc"]) for r in attempts]
    require(stamps == sorted(stamps), f"Attempt timestamps out of order: {folder}")
    rows = [verified_attempt(store, pair, stage, start, finish)
            for stage, start, finish in zip(submitted, attempts[::2], attempts[1::2], strict=True)]
    require(read_json(folder / "output.json") == dict(
        pair_id=pair["key"], qid=pair["qid"], model=pair["model"], seed=pair["seed"],
        retrieved_ids=pair["retrieved_ids"], disposition=disposition, validation=gated["validation"],
        stage_keys={name: row["stage_key"] for name, row in named.items()},
        stage_status={name: row["status"] for name, row in named.items()},
        physical_submissions=len(rows)), f"Pair output differs from verified stage records: {folder}")
    answers = [dict(row, disposition=disposition, cohort=pair["cohort"],
                    retrieved_ids=pair["retrieved_ids"]) for row in rows if row["usable_answer"]]
    require(len(answers) != 2 or {r["arm"] for r in answers} == set(ARMS),
            f"Duplicated usable Writer arms: {folder}")
    summary = dict(
        pair_id=pair["key"], qid=pair["qid"], number=pair["number"], model=pair["model"],
        seed=pair["seed"], cohort=pair["cohort"], disposition=disposition,
        plan_validation=gated["validation"], paired_usable=len(answers) == 2,
        retrieved_ids=pair["retrieved_ids"],
        stage_keys={name: row["stage_key"] for name, row in named.items()},
        stage_statuses=[dict(role=s["stage"], arm=s["branch"], status=s["status"],
                             finish_reason=s["finish_reason"], physical_attempts=s["physical_attempts"])
                        for s in stages],
        submissions=[{k: v for k, v in row.items() if k != "text"} for row in rows],
    )
    return (answers if len(answers) == 2 else []), rows, summary


def anonymous(question, expected, answers):
    """Assign stable slots before removing any incomplete pairs."""
    slots = sorted(((p["key"], arm) for p in expected for arm in ARMS),
                   key=lambda item: digest(["B31-SR-live-blind-v1", *item]))
    aliases = dict(zip(slots, LABELS, strict=True))
    return sorted((dict(row, number=question["number"], label=aliases[row["pair_id"], row["arm"]])
                   for row in answers), key=lambda row: row["label"])


def settled(folder):
    return (folder / "output.json").is_file() and not (folder / "run.lock").exists()


def view_question(question, expected, *, allow_incomplete=False):
    paths = [run_path(LIVE_ROOT, p) for p in expected]
    require(all(map(settled, paths)), f"Question {question['number']} is still generating")
    answers = [answer for pair, path in zip(expected, paths, strict=True)
               for answer in verify_pair(pair, question, path)[0]]
    require(answers and (allow_incomplete or len(answers) == 8),
            f"Question {question['number']} has incomplete Writer pairs")
    return {k: question[k] for k in ("number", "question", "reference", "facts", "note")} | dict(
        answers={row["label"]: row["text"] for row in anonymous(question, expected, answers)})


def batch_windows(path):
    if path is None:
        return []
    windows = {}
    for event in read_jsonl(path):
        key = event["invocation_id"]
        time = datetime.fromisoformat(event["timestamp_utc"])
        if event["event"] == "started":
            require(key not in windows, f"Repeated invocation start: {key}")
            windows[key] = (time, None)
        else:
            require(event["event"] in {"finished", "interrupted"} and key in windows,
                    f"Unexpected archive batch event: {event}")
            first, end = windows[key]
            require(end is None and first <= time, f"Overlapping invocation events: {key}")
            windows[key] = (first, time)
    ordered = sorted((start, stop, key) for key, (start, stop) in windows.items())
    return [(key, start, stop or (ordered[i + 1][0] if i + 1 < len(ordered) else None))
            for i, (start, stop, key) in enumerate(ordered)]


def assign_batch(row, windows):
    started = datetime.fromisoformat(row["attempt_started_utc"])
    finished = datetime.fromisoformat(row["attempt_finished_utc"])
    candidates = [key for key, start, stop in windows
                  if start <= started and (stop is None or finished <= stop)]
    require(not windows or len(candidates) == 1, f"Cannot assign attempt to a unique batch: {row['attempt_id']}")
    row["submission_batch"] = candidates[0] if candidates else None


def load_live(live_root=LIVE_ROOT, allow_incomplete=False, *, batch_log=None):
    """Verify this batch and return only complete R/SR pairs for metric comparison."""
    pairs = frozen_pairs()
    expected_paths = {run_path(live_root, p) for p in pairs}
    manifests = {p.parent for p in live_root.glob("*/*/manifest.json")}
    require(manifests <= expected_paths, "Unexpected pair run in SR archive")
    # A partially written run may contain unresolved attempts and cannot be certified as complete.
    require(all(map(settled, manifests)), "At least one started pair run is not settled")
    if not allow_incomplete:
        require(manifests == expected_paths, "Not all 160 Writer pairs have a terminal archive")
    windows = batch_windows(BATCH_LOG if live_root == LIVE_ROOT and batch_log is None else batch_log)
    verified_questions, answers, records, attempts = [], [], [], []
    incomplete = []
    for q, expected in question_groups(pairs):
        usable = []
        for pair in expected:
            path = run_path(live_root, pair)
            if path not in manifests:
                incomplete.append(pair["key"])
                continue
            paired, rows, record = verify_pair(pair, q, path)
            for row in [*rows, *paired, *record["submissions"]]:
                assign_batch(row, windows)
            record["planner"] = next((row for row in record["submissions"] if row["role"] == "planner"), None)
            record["writer_batches"] = {row["arm"]: row["submission_batch"] for row in paired}
            batches = set(record["writer_batches"].values())
            record["writer_timing"] = ("cross_batch" if len(batches) > 1 else
                                       "same_batch" if batches else "incomplete")
            if not paired:
                incomplete.append(pair["key"])
            usable.extend(paired)
            records.append(record)
            attempts.extend(rows)
        if usable:
            verified_questions.append({k: v for k, v in q.items() if k != "passages"})
            answers.extend(anonymous(q, expected, usable))
    require(len({r["attempt_id"] for r in attempts}) == len(attempts) <= 480
            and len({a["stage_key"] for a in answers}) == len(answers) == 2 * (160 - len(incomplete)),
            "Run counters, attempt IDs or answer IDs cannot be reconciled")
    if not allow_incomplete:
        require(not incomplete and len(attempts) == 480, f"Incomplete SR pairs: {len(incomplete)}")
    failures = [r for r in attempts if r["status"] != "success"]
    provider_ids = [r["provider_request_id"] for r in attempts if r.get("provider_request_id")]
    require(len(set(provider_ids)) == len(provider_ids), "Repeated provider request ID")
    usage = Counter()
    for row in attempts:
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            if key in row.get("usage", {}):
                usage[key] += row["usage"][key]
    stamps = lambda key: [r[key] for r in attempts]
    report = dict(
        questions=40, paired_questions=len(verified_questions), request_pairs=160,
        complete_pairs=len(answers) // 2, writer_answers=len(answers),
        physical_submissions=len(attempts), canonical_submissions=len(attempts),
        recovery_submissions=0, successful_submissions=len(attempts) - len(failures),
        failed_submissions=len(failures), provider_request_ids=len(provider_ids),
        submissions_by_role=dict(Counter(row["role"] for row in attempts)),
        pair_dispositions=dict(Counter(row["disposition"] for row in records)),
        complete_pair_dispositions=dict(Counter(row["disposition"] for row in records if row["paired_usable"])),
        writer_timing=dict(Counter(row["writer_timing"] for row in records)),
        incomplete_pairs=incomplete, failed_attempts=failures,
        first_attempt_utc=min(stamps("attempt_started_utc"), default=None),
        last_response_utc=max(stamps("attempt_finished_utc"), default=None),
        usage=dict(usage), requests_sha256=file_hash(REQUESTS), original_rubric_sha256=file_hash(AUDIT),
        pairs=records,
    )
    return verified_questions, answers, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--view", nargs="+", metavar="NUMBER", help="print anonymous answers and the original facts")
    mode.add_argument("--ready", action="store_true", help="show settled question numbers")
    mode.add_argument("--verify", action="store_true", help="write generation and submission checks")
    parser.add_argument("--allow-incomplete", action="store_true",
                        help="include only complete paired arms and disclose excluded pairs")
    args = parser.parse_args()
    if args.verify:
        _, _, report = load_live(allow_incomplete=args.allow_incomplete)
        atomic_json(LIVE_RESULTS / "generation_verification.json", report)
        print(f"Verified {report['complete_pairs']}/160 SR pairs, {report['writer_answers']} paired answers, "
              f"{report['physical_submissions']} physical submissions.")
        return
    groups = {q["number"]: (q, p) for q, p in question_groups(frozen_pairs())}
    if args.ready:
        ready = []
        for number, (q, expected) in groups.items():
            paths = [run_path(LIVE_ROOT, p) for p in expected]
            if not all(map(settled, paths)):
                continue
            complete = [bool(verify_pair(pair, q, path)[0])
                        for pair, path in zip(expected, paths, strict=True)]
            if all(complete) or (args.allow_incomplete and any(complete)):
                ready.append(number)
        print(" ".join(ready))
        return
    numbers = [number.zfill(2) for number in args.view]
    require(set(numbers) <= groups.keys(), "Unknown question number")
    result = [view_question(*groups[number], allow_incomplete=args.allow_incomplete) for number in numbers]
    print(json.dumps(result[0] if len(result) == 1 else result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
