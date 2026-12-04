"""Guard future B31 Writer requests and audit the equivalent B3 requests."""

import argparse
from collections import Counter

from controls import (B3, D_ONLY, EXPANSION, TRANSFER, RunStore, atomic_json,
                      build_messages, build_payload, digest, file_hash, load_protocol,
                      read_json, relative, require, sanitized_passages, text_hash)
from workflow import validate_plan


RESULTS = B3.parent / "route_b31/results/planning"


def writer_request(protocol, question, passages, seed, planner=None):
    """Keep the B3 prompting for valid plans and mark successful invalid plans for fallback."""
    passages = sanitized_passages(passages)
    disposition = "no_planning"
    candidate, validation = None, None
    if planner is not None:
        if planner["status"] != "success":
            return dict(disposition="planner_failed", validation=None, payload=None)
        validation = validate_plan(planner["final_text"], passages, planner["finish_reason"])
        if validation["parse_status"] == "valid":
            candidate = planner["final_text"]
            disposition = "plan_used"
        else:
            disposition = "invalid_plan_fallback"
        validation = {**validation, "forward_raw": candidate is not None}
    messages = build_messages(protocol, "writer", question, passages, plan=candidate)
    return dict(disposition=disposition, validation=validation,
                payload=build_payload(protocol, "writer", seed, messages))


def verify_row(directory, manifest, row, task, model, cohort, passages, validation_field,
               output_filename="output.json"):
    protocol = load_protocol()
    protocol["model"]["id"] = model
    store = RunStore(directory, manifest["inputs"])
    require(store.signature == manifest["signature"], f"Manifest mismatch: {directory}")
    plan_key, writer_key = row["stage_keys"]
    plan, writer = store.cache(plan_key), store.cache(writer_key)
    qid, seed, condition = row["task_id"], row["seed"], row["condition"]
    require(plan and writer and plan["stage"] == "planner" and writer["stage"] == "writer"
            and plan["status"] == writer["status"] == "success" and writer["finish_reason"] == "stop"
            and writer["parent_stage_keys"] == [plan_key] and not plan["parent_stage_keys"]
            and all((s["task_id"], s["seed"], s["branch"], s["request"]["model"])
                    == (qid, seed, condition, model) for s in (plan, writer))
            and (writer["final_text"], writer["text_sha256"]) == (row["final_text"], row["text_sha256"]),
            f"Plan/writer archive lineage mismatch: {directory}/{qid}/{seed}")
    validation = validate_plan(plan["final_text"], passages, plan["finish_reason"])
    validation_path = directory / "validations" / f"{plan_key}.plan.json"
    require(validation == row[validation_field]
            and read_json(validation_path) == dict(kind="plan", run_signature=store.signature,
                                                  stage_key=plan_key, result=validation),
            f"Plan validation mismatch: {validation_path}")
    question = task["question"]
    archived_plan = build_payload(protocol, "planner", seed, build_messages(
        protocol, "planner", question, passages))
    archived_writer = build_payload(protocol, "writer", seed, build_messages(
        protocol, "writer", question, passages, plan=plan["final_text"]))
    require(plan["request"] == archived_plan and writer["request"] == archived_writer
            and writer["request"]["messages"][1]["content"].endswith(
                f"<prewriting_material>\n{plan['final_text']}\n</prewriting_material>\nAnswer in 70 to 90 words."),
            f"Raw plan forwarding mismatch: {directory}/{qid}/{seed}")
    prospective = writer_request(protocol, question, passages, seed, plan)
    invalid = validation["parse_status"] != "valid"
    if invalid:
        expected_fallback = writer_request(protocol, question, passages, seed)["payload"]
        require(prospective["disposition"] == "invalid_plan_fallback"
                and not prospective["validation"]["forward_raw"]
                and prospective["payload"] == expected_fallback
                and prospective["payload"] != archived_writer,
                f"Invalid plan entered B31 Writer input: {directory}/{qid}/{seed}")
    else:
        require(prospective["disposition"] == "plan_used"
                and prospective["payload"] == archived_writer,
                f"B31 unexpectedly changed a valid plan input: {directory}/{qid}/{seed}")
    return dict(cohort=cohort, qid=qid, model=model, seed=seed, condition=condition,
                validation=validation, raw_plan_forwarded_in_b3=True,
                b31_disposition=prospective["disposition"],
                b3_output=relative(directory / output_filename),
                b3_planner_stage=relative(directory / "stages" / f"{plan_key}.json"),
                b3_writer_stage=relative(directory / "stages" / f"{writer_key}.json"),
                b3_validation=relative(validation_path), plan_sha256=text_hash(plan["final_text"]),
                retrieved_ids=[passage["id"] for passage in passages],
                b3_payload_sha256=writer["request_sha256"],
                b31_payload_sha256=digest(prospective["payload"]))


def iter_archives():
    design = read_json(EXPANSION / "data/design.json")
    require(file_hash(B3 / "source/protocol.json") == design["protocol_sha256"],
            "Frozen B3 protocol hash mismatch")
    qwen, deepseek = design["models"]
    original = read_json(D_ONLY / "design.json")
    supplemental = B3 / "formal/module_context_asqa_deepseek"
    asqa_qwen_root = B3 / "runs/test20_two_seeds"
    asqa_qwen_manifest = read_json(asqa_qwen_root / "manifest.json")
    asqa_qwen_inputs = asqa_qwen_manifest["inputs"]
    asqa_qwen_tasks = {t["task_id"]: t for t in asqa_qwen_inputs["tasks"]}
    require(asqa_qwen_inputs["protocol"]["model"]["id"] == qwen, "ASQA primary model mismatch")
    for row in read_json(asqa_qwen_root / "outputs.json"):
        condition = row["condition"]
        if condition in ("P", "RP"):
            task = asqa_qwen_tasks[row["task_id"]]
            passages = asqa_qwen_inputs["retrievals"][row["task_id"]]["passages"] if condition == "RP" else []
            yield (asqa_qwen_root, asqa_qwen_manifest, row, task, qwen, f"ASQA original {condition}",
                   sanitized_passages(passages), "plan_validation", "outputs.json")

    blocks = (
        ("LFRQA original S", TRANSFER, "LFRQA", design["original_ids"]["LFRQA"],
         design["models"], "S", original["questions"]),
        ("LFRQA added S", EXPANSION, "LFRQA", design["new_ids"]["LFRQA"],
         design["models"], "S", design["questions"]["LFRQA"]),
        ("ASQA DeepSeek original S", TRANSFER, "ASQA", design["original_ids"]["ASQA"],
         [deepseek], "S", original["questions"]),
        ("ASQA added S", EXPANSION, "ASQA", design["new_ids"]["ASQA"],
         design["models"], "S", design["questions"]["ASQA"]),
        ("ASQA DeepSeek SR", supplemental, "ASQA",
         design["original_ids"]["ASQA"] + design["new_ids"]["ASQA"],
         [deepseek], "SR", read_json(supplemental / "data/design.json")["questions"]),
    )
    for cohort, archive, domain, ids, models, condition, questions in blocks:
        for qid in ids:
            task = dict(task_id=qid, split="test", question=questions[qid])
            for model in models:
                for seed in design["seeds"]:
                    directory = archive / "results/generation" / domain / model / condition / f"{qid}_{seed}"
                    manifest = read_json(directory / "manifest.json")
                    row = read_json(directory / "output.json")
                    inputs = manifest["inputs"]
                    require(inputs["task"] == task and (row["task_id"], row["seed"], row["model"]) ==
                            (qid, seed, model), f"Wrong planning archive key: {directory}")
                    yield (directory, manifest, row, task, model, cohort,
                           sanitized_passages(inputs["passages"]), "validation")


def verify_extra_paths():
    protocol = load_protocol()
    question, passages, seed = "Question used for offline fixtures?", [
        {"id": "supported", "title": "Title", "text": "One fixed passage."}], 1729
    template = dict(target="Entity", requested_attribute="Method",
                    answer_points=[dict(point="Target fact", source=["invalid_source"])], unresolved=[])
    import json

    direct = writer_request(protocol, question, passages, seed)
    raw = {"status": "success", "final_text": json.dumps(template), "finish_reason": "stop"}
    unknown_source = writer_request(protocol, question, passages, seed, raw)
    require(unknown_source["validation"]["errors"] == ["unknown_source_id"]
            and unknown_source["payload"] == direct["payload"], "Source whitelist gate failed")
    raw["final_text"] = json.dumps({**template, "answer_points": [
        {**template["answer_points"][0], "source": ["supported"]}]})
    truncated = writer_request(protocol, question, passages, seed, {**raw, "finish_reason": "length"})
    require(truncated["validation"]["errors"] == ["incomplete_response"]
            and truncated["payload"] == direct["payload"], "Truncation gate failed")
    failed = writer_request(protocol, question, passages, seed, {"status": "http_503"})
    require(failed == dict(disposition="planner_failed", validation=None, payload=None),
            "Planner execution failure must stay blocked")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    rows = [verify_row(*args) for args in iter_archives()]
    require(len({(r["cohort"], r["qid"], r["model"], r["seed"]) for r in rows}) == len(rows) == 440,
            "Planning archive coverage incomplete")
    counts = {}
    for row in rows:
        bucket = counts.setdefault(row["cohort"], Counter())
        bucket["total"] += 1
        bucket[row["b31_disposition"]] += 1
        if row["validation"]["within_target_words"] is False:
            bucket["valid_outside_target_words"] += 1
    verify_extra_paths()
    invalid = [row for row in rows if row["b31_disposition"] == "invalid_plan_fallback"]
    output = dict(archive_rows_checked=len(rows), by_archive=counts, invalid_forwarded=invalid,
                  synthetic_checks=["unknown_source_id", "incomplete_response", "planner_failed"],
                  api_calls=0)
    atomic_json(RESULTS / "plan_gate_rows.json", rows)
    atomic_json(RESULTS / "plan_gate_verification.json", output)
    print(f"Verified {len(rows)} archive plans and Writer requests. "
          f"B31 preserved {len(rows) - len(invalid)} valid and gated {len(invalid)} invalid inputs.")


if __name__ == "__main__":
    main()
