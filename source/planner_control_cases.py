"""Replay selected frozen SR plans with manually authored offline verdict fixtures."""
import json

from archive import index
from controls import ROOT, digest, load_protocol, read_json, require, sanitized_passages
from plan_gate import writer_request
from planner_evidence_gate import apply_verdicts, verifier_request
from sr_control import frozen_writer_pair
from sr_fact_trace import ANNOTATIONS, check_review, collect


CASES = ROOT / "data/controls/planner_archived_cases.json"


def reviewed_events(cases):
    event_keys = {case["event"] for case in cases}
    notes = index((row for path in ANNOTATIONS for row in read_json(path)), lambda row: row["event_id"])
    numbers = {key.split("|", 1)[0] for key in event_keys}
    events = {}
    for question in collect(numbers):
        for pair in question["pairs"]:
            for event in pair["events"]:
                key = event["event_id"]
                if key in event_keys:
                    trace = check_review(notes[key], question, pair, event)
                    events[key] = (question, pair, event, trace)
    require(set(events) == event_keys, "A fixture event no longer matches the frozen archive")
    return events


def requirements_case(case, context, instruction):
    _, pair, event, trace = context
    points = pair["planner"]["answer_points"]
    combined = " ".join(point["point"] for point in points).lower()
    require(all(clause in instruction for clause in case["expected_instructions"]), case["event"])
    require(trace["plan_status"] == case["expected_plan_status"]
            and trace["evidence_status"] == case["expected_evidence_status"]
            and all(term.lower() in combined for term in case["plan_terms"])
            and all(term.lower() not in combined for term in case["absent_plan_terms"]), case["event"])
    if "expected_point_source" in case:
        term = case["plan_terms"][0]
        require(any(term in point["point"] and case["expected_point_source"] in point["source"]
                    for point in points), case["event"])
    return dict(event=case["event"], acceptance=case["acceptance"], fact=event["fact"]["claim"],
                archived_planner_path=pair["stage_paths"]["planner"],
                archived_plan_status=trace["plan_status"], evidence_status=trace["evidence_status"],
                evidence_quotes=trace["evidence_links"], prompt_clauses_checked=case["expected_instructions"])


def verdict_response(verdicts):
    return dict(status="success", finish_reason="stop",
                final_text=json.dumps({"verdicts": verdicts}, ensure_ascii=False))


def evidence_case(case, context):
    question, pair, event, trace = context
    planner, archived_r, archived_sr = [read_json(ROOT / pair["stage_paths"][role])
                                        for role in ("planner", "R", "SR")]
    passages = sanitized_passages(question["passages"])
    protocol = load_protocol()
    protocol["model"]["id"] = pair["model"]
    seed, question_text = pair["seed"], question["question"]
    verdicts = []
    for point in case["points"]:
        archived_point = pair["planner"]["answer_points"][point["index"] - 1]
        require(point["point_contains"] in archived_point["point"], (case["event"], point["index"]))
        verdicts.append({field: point[field] for field in ("index", "status", "quotes")})
    response = verdict_response(verdicts)
    request = verifier_request(protocol, question_text, passages, seed, planner)
    require(request is not None and request["model"] == pair["model"] and request["seed"] == seed,
            f"Archived valid plan did not produce a matching verifier request: {case['event']}")
    result = apply_verdicts(planner, passages, response)
    wanted_kept = [row["index"] for row in verdicts if row["status"] in {"supported", "model_knowledge"}]
    wanted_dropped = [row["index"] for row in verdicts if row["index"] not in wanted_kept]
    require(result["disposition"] == case["expected_disposition"]
            and result["kept_indices"] == wanted_kept and result["dropped_indices"] == wanted_dropped,
            (case["event"], result))
    base = frozen_writer_pair(protocol, question_text, passages, seed, archived_r["request"], planner)
    require(base["payload"] == archived_sr["request"], case["event"])
    candidate = result["candidate"]
    if candidate is None:
        actual = writer_request(protocol, question_text, passages, seed)["payload"]
        require(not wanted_kept and actual == archived_r["request"], case["event"])
    else:
        original = pair["planner"]
        expected = {**original, "answer_points": [original["answer_points"][i - 1] for i in wanted_kept]}
        require(json.loads(candidate["final_text"]) == expected, case["event"])
        if not wanted_dropped:
            require(candidate["final_text"] == planner["final_text"], case["event"])
        actual = frozen_writer_pair(protocol, question_text, passages, seed, archived_r["request"],
                                    candidate)["payload"]
    return dict(event=case["event"], acceptance=case["acceptance"], fact=event["fact"]["claim"],
                archival_evidence=trace["evidence_links"], archived_stage_paths=pair["stage_paths"],
                fixture_verdicts=verdicts, verifier_request_sha256=digest(request),
                disposition=result["disposition"], kept_indices=wanted_kept, dropped_indices=wanted_dropped,
                baseline_writer_request_sha256=digest(base["payload"]),
                fixture_writer_request_sha256=digest(actual), exact_archived_r=actual == archived_r["request"],
                exact_archived_sr=actual == archived_sr["request"])


def malformed_verdicts(case, context):
    question, pair, _, _ = context
    planner = read_json(ROOT / pair["stage_paths"]["planner"])
    passages = sanitized_passages(question["passages"])
    original = [{field: point[field] for field in ("index", "status", "quotes")} for point in case["points"]]
    require(case["expected_disposition"] == "all_kept" and len(original) >= 2
            and original[0]["status"] == "supported", case["event"])
    wrong_but_real_id = passages[1]["id"]
    wrong_but_real_quote = passages[1]["text"].split(".")[0]
    first = original[0]

    def variant(**changes):
        return verdict_response([{**first, **changes}, *original[1:]])

    fixtures = {
        "unknown_source_id": variant(quotes=[{**first["quotes"][0], "passage_id": "unknown_fixture_id"}]),
        "not_exact_quote": variant(quotes=[{**first["quotes"][0], "quote": "Not in the frozen archive."}]),
        "uncited_real_passage": variant(quotes=[{"passage_id": wrong_but_real_id, "quote": wrong_but_real_quote}]),
        "empty_support": variant(quotes=[]),
        "undeclared_model_knowledge": variant(status="model_knowledge", quotes=[]),
        "unexpected_rewrite": variant(replacement="This synthetic text must stay out of the Writer."),
        "missing_index": verdict_response(original[1:]),
        "repeated_index": verdict_response([first, *original[:1], *original[2:]]),
        "incomplete_response": {**verdict_response(original), "finish_reason": "length"},
    }
    return {name: verify_rejection(planner, passages, verifier, name) for name, verifier in fixtures.items()}


def verify_rejection(planner, passages, verifier, name):
    result = apply_verdicts(planner, passages, verifier)
    require(result["disposition"] == "invalid_verifier_fallback" and result["candidate"] is None,
            (name, result))
    return result["error"]


def run_cases(requirements_instruction, control="both"):
    require(control in {"requirements", "evidence", "both"}, control)
    cases = read_json(CASES)
    a_cases = cases["requirements_cases"] if control in {"requirements", "both"} else []
    b_cases = cases["evidence_cases"] if control in {"evidence", "both"} else []
    events = reviewed_events([*a_cases, *b_cases])
    results = {
        "requirements_cases": [requirements_case(row, events[row["event"]], requirements_instruction)
                               for row in a_cases],
        "evidence_cases": [evidence_case(row, events[row["event"]]) for row in b_cases],
    }
    if b_cases:
        all_kept = next(case for case in b_cases if case["expected_disposition"] == "all_kept")
        results["malformed_verdicts"] = malformed_verdicts(all_kept, events[all_kept["event"]])
    return results
