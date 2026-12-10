"""Freeze and verify independent LFRQA Planner controls without contacting a provider."""
import argparse
from collections import Counter
from copy import deepcopy

from archive import index
from controls import (ROOT, atomic_json, build_messages, build_payload,
                      check_only_text_changes, digest, file_hash, load_protocol,
                      read_json, require, sanitized_passages)
from plan_gate import writer_request
from planner_evidence_gate import apply_verdicts, verifier_request
from sr_control import AUDIT, OUTPUT as SR, PREWRITING, collect, frozen_writer_pair
from sr_fact_trace import ANNOTATIONS, PAIRED, frozen_stage


OUTPUT = SR.parent / "planner"
ORIGINAL_INSTRUCTION = (
    "Identify the target entity or event and the requested attribute. "
    "Distinguish materially different interpretations only when warranted. "
    "Attach proposed answer points to the correct target and their sources. "
    "Record information still missing."
)
REQUIREMENTS_INSTRUCTION = (
    "First list the distinct requests, target or platform, and explicit conditions from the question. "
    "For each request, identify the relevant passage and exact supporting phrase before drafting an answer point. "
    "Skip evidence for a different target, platform, version, or action. "
    "Use model_knowledge for directly relevant facts you know with confidence. "
    "Put unanswered or uncertain requests in unresolved. "
    "Keep this checklist internal. In the JSON, make each point answer a stated request and preserve its "
    "applicable conditions. Record its source IDs in the existing source field."
)


def requirements_planner(protocol, question, passages, seed, control):
    changed = deepcopy(protocol)
    system = changed["prompts"]["planner"]["system"]
    require(system.count(ORIGINAL_INSTRUCTION) == 1, "Original Planner instruction drifted")
    changed["prompts"]["planner"]["system"] = system.replace(ORIGINAL_INSTRUCTION, REQUIREMENTS_INSTRUCTION)
    treatment = build_payload(changed, "planner", seed, build_messages(changed, "planner", question, passages))
    reconstructed = deepcopy(control)
    reconstructed["messages"][0]["content"] = changed["prompts"]["planner"]["system"]
    require(control["messages"][0]["content"] == system and treatment == reconstructed,
            "Requirements-first must only replace the Planner system paragraph")
    return treatment


def requirement_writers(protocol, question, passages, seed, no_plan, baseline, treatment):
    """Bind independently generated original and requirements-first plans through the same v31 gate."""
    return {
        arm: frozen_writer_pair(protocol, question, passages, seed, no_plan, plan)
        for arm, plan in (("baseline_sr", baseline), ("requirements_sr", treatment))
    }


def evidence_writers(protocol, question, passages, seed, no_plan, baseline, verifier):
    """Bind the same original plan with and without the additional evidence check."""
    original = frozen_writer_pair(protocol, question, passages, seed, no_plan, baseline)
    checked = apply_verdicts(baseline, passages, verifier)
    if checked["candidate"] is None:
        revised = writer_request(protocol, question, passages, seed)
        require(revised["payload"] == no_plan, "Evidence fallback must be the frozen no-plan Writer")
    else:
        revised = frozen_writer_pair(protocol, question, passages, seed, no_plan, checked["candidate"])
    if checked["disposition"] in {"all_kept", "planner_failed", "invalid_plan_fallback"}:
        require(original["payload"] == revised["payload"], "Shared-plan Writer behavior diverged")
    return {"baseline_sr": original, "evidence_sr": revised, "evidence_check": checked}


def verify_archived_block(protocol, pair, question, passages, meta, archived_writers):
    key, seed = pair["key"], pair["seed"]
    no_plan = pair["r_writer_request"]
    archived = frozen_stage(meta["planner"], "planner", "SR")
    baseline = build_payload(protocol, "planner", seed, build_messages(protocol, "planner", question, passages))
    require(meta["pair_id"] == key and meta["disposition"] == "plan_used" and meta["paired_usable"]
            and meta["retrieved_ids"] == pair["retrieved_ids"]
            and baseline == archived["request"] == pair["sr_planner_request"], f"Baseline plan mismatch: {key}")
    original_writer = frozen_writer_pair(protocol, question, passages, seed, no_plan, archived)
    r, sr = [frozen_stage(archived_writers[(key, arm)], "writer", arm) for arm in ("R", "SR")]
    require(original_writer["disposition"] == "plan_used"
            and sr["request"] == original_writer["payload"] and sr["parent_stage_keys"] == [archived["stage_key"]]
            and r["request"] == no_plan and not r["parent_stage_keys"], f"Archived Writer mismatch: {key}")
    return archived, original_writer["payload"]


def verify_requirements_block(protocol, pair, question, passages, raw, archived_writer):
    """Use a distinct but equivalent raw string to prove Writer isolation without a generated plan."""
    seed = pair["seed"]
    treatment = requirements_planner(protocol, question, passages, seed, pair["sr_planner_request"])
    fixture = {**raw, "final_text": raw["final_text"] + "\n"}
    writers = requirement_writers(protocol, question, passages, seed, pair["r_writer_request"], raw, fixture)
    require(writers["baseline_sr"]["payload"] == archived_writer and writers["requirements_sr"]["disposition"] == "plan_used",
            f"Requirements Writer gate or baseline differs: {pair['key']}")
    check_only_text_changes(archived_writer, writers["requirements_sr"]["payload"],
                            PREWRITING.format(raw["final_text"]), PREWRITING.format(fixture["final_text"]), pair["key"])
    return treatment


VERIFIER_SLOT = "__B31_INSERT_FRESH_BASELINE_PLANNER_JSON_HERE__"


def verify_evidence_block(protocol, pair, question, passages, raw, archived_writer):
    seed = pair["seed"]
    no_plan = pair["r_writer_request"]
    verifier = verifier_request(protocol, question, passages, seed, raw)
    require(verifier is not None, f"Valid baseline plan failed to build the verifier: {pair['key']}")
    template = deepcopy(verifier)
    user_message = verifier["messages"][1]["content"]
    require(VERIFIER_SLOT not in user_message and user_message.count(raw["final_text"]) == 1,
            f"Verifier input must have one raw Planner value: {pair['key']}")
    template["messages"][1]["content"] = user_message.replace(raw["final_text"], VERIFIER_SLOT, 1)
    check_only_text_changes(template, verifier, VERIFIER_SLOT, raw["final_text"], pair["key"])
    question_and_evidence = pair["sr_planner_request"]["messages"][1]["content"].rsplit("\n", 1)[0]
    require(user_message.startswith(question_and_evidence + "\n")
            and all(verifier[name] == no_plan[name] for name in ("model", "seed", "stream", *protocol["sampling"])),
            f"Verifier changed frozen question, top-3 or sampling: {pair['key']}")
    malformed = dict(status="success", finish_reason="stop", final_text="{")
    writers = evidence_writers(protocol, question, passages, seed, no_plan, raw, malformed)
    require(writers["baseline_sr"]["payload"] == archived_writer and writers["evidence_sr"]["payload"] == no_plan
            and writers["evidence_check"]["disposition"] == "invalid_verifier_fallback", f"Evidence fallback differs: {pair['key']}")
    return template, digest(verifier)


def budgets(n):
    schedule = {
        "requirements_only": dict(original_planner=n, requirements_planner=n, evidence_verifier=0, writer=2*n),
        "evidence_only": dict(original_planner=n, requirements_planner=0, evidence_verifier=n, writer=2*n),
        "both_shared_baseline": dict(original_planner=n, requirements_planner=n, evidence_verifier=n, writer=3*n),
        "both_separate_baselines": dict(original_planner=2*n, requirements_planner=n, evidence_verifier=n, writer=4*n),
    }
    return {name: dict(**counts, total=sum(counts.values())) for name, counts in schedule.items()}


def freeze(control="both"):
    from planner_control_cases import run_cases

    original, source_verification = collect()
    require(original == read_json(SR / "requests.json") and source_verification == read_json(SR / "verification.json"),
            "B3 inputs or original v31 SR−R design changed")
    questions = index(read_json(AUDIT), lambda q: q["qid"])
    fact_counts = Counter(f["kind"] for q in questions.values() for f in q["facts"])
    require(fact_counts == {"core": 150, "supplement": 62}, f"Frozen scoring rubric changed: {fact_counts}")
    live = read_json(PAIRED)
    stage_index = index(live["generation"]["pairs"], lambda row: row["pair_id"])
    writer_index = index(live["answers"], lambda row: (row["pair_id"], row["arm"]))
    require(set(stage_index) == {pair["key"] for pair in original} and len(writer_index) == 320,
            "Live SR−R baseline roster changed")
    protocol = load_protocol()
    include_a = control in ("requirements", "both")
    include_b = control in ("evidence", "both")
    rows = []
    for pair in original:
        q = questions[pair["qid"]]
        question = q["question"]
        passages = sanitized_passages(q["passages"])
        require([p["id"] for p in passages] == pair["retrieved_ids"], f"Top-3 mismatch: {pair['key']}")
        protocol["model"]["id"] = pair["model"]
        meta = stage_index[pair["key"]]
        raw, archived_writer = verify_archived_block(protocol, pair, question, passages, meta, writer_index)
        row = {name: pair[name] for name in (
            "key", "qid", "number", "model", "seed", "cohort", "question_sha256", "retrieved_ids",
            "evidence_text_sha256", "reference_block_sha256", "r_writer_request_sha256",
            "sr_planner_request_sha256",
        )}
        row.update(baseline_planner_request=pair["sr_planner_request"], writer_no_plan_request=pair["r_writer_request"],
                   baseline_rehearsal=dict(planner_stage=meta["planner"]["stage_path"],
                                           planner_text_sha256=raw["text_sha256"],
                                           sr_writer_request_sha256=digest(archived_writer)))
        if include_a:
            treatment = verify_requirements_block(protocol, pair, question, passages, raw, archived_writer)
            row.update(requirements_planner_request=treatment, requirements_planner_request_sha256=digest(treatment))
        if include_b:
            template, rehearsal_hash = verify_evidence_block(protocol, pair, question, passages, raw, archived_writer)
            row.update(evidence_verifier_template=template, evidence_verifier_template_sha256=digest(template),
                       evidence_verifier_rehearsal_request_sha256=rehearsal_hash)
        rows.append(row)
    n = len(rows)
    writer_bindings = {"requirements": 2 * n if include_a else 0, "evidence": 2 * n if include_b else 0}
    cases = run_cases(REQUIREMENTS_INSTRUCTION, control=control)
    spec = dict(control=control, block_count=n, api_submissions=0, comparators={},
                baseline="Run the frozen baseline Planner and use the original B31 gate for baseline_sr.",
                writer="Bind each gated plan in the frozen Writer prewriting slot and use the exact no-plan request for fallback.")
    if include_a:
        spec["comparators"]["requirements"] = ["baseline_sr", "requirements_sr"]
        spec["requirements"] = "Run the alternate Planner and use the original B31 gate for requirements_sr."
    if include_b:
        spec["comparators"]["evidence"] = ["baseline_sr", "evidence_sr"]
        spec["evidence"] = "Insert the current baseline plan in the verifier template only for an eligible plan."
        spec["verifier_plan_slot"] = VERIFIER_SLOT
    spec["blocks"] = rows
    inputs = (SR / "requests.json", SR / "verification.json", PAIRED, AUDIT, *ANNOTATIONS,
              ROOT / "data/controls/planner_archived_cases.json", ROOT / "source/planner_controls.py",
              ROOT / "source/planner_control_cases.py", ROOT / "source/planner_evidence_gate.py")
    checked = dict(
        control=control, blocks=n, questions=len(questions), models=source_verification["models"],
        seeds=source_verification["seeds"], by_cohort=dict(Counter(r["cohort"] for r in rows)),
        ordered_top3_bindings=n, passage_slot_bindings=3*n, archived_stage_records=3*n,
        requirements_prompt_only_diffs=n if include_a else 0,
        evidence_exact_baseline_rehearsals=n if include_b else 0,
        evidence_invalid_verifier_exact_no_plan=n if include_b else 0,
        writer_input_bindings=writer_bindings,
        original_core_facts=fact_counts["core"], original_supplemental_facts=fact_counts["supplement"],
        archived_case_rehearsals=cases, budgets=budgets(n),
        budget_rule="One submission per stage, with eligible baseline plans. Provider retries excluded.",
        api_submissions=0,
        request_bundle_sha256=digest(spec),
        b31_input_file_sha256={path.relative_to(ROOT).as_posix(): file_hash(path) for path in inputs},
        b3_file_sha256=source_verification["b3_file_sha256"],
    )
    return spec, checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", required=True, help="Verify and write offline request artifacts")
    parser.add_argument("--control", choices=("both", "requirements", "evidence"), default="both")
    args = parser.parse_args()
    requests, checked = freeze(args.control)
    destination = OUTPUT if args.control == "both" else OUTPUT / args.control
    atomic_json(destination / "requests.json", requests)
    atomic_json(destination / "verification.json", checked)
    print(f"Verified {checked['blocks']} frozen blocks for {args.control}; 0 provider submissions.")


if __name__ == "__main__":
    main()
