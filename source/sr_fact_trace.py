"""Trace frozen SR−R core fact changes against original evidence and actual drafts."""
import argparse
from collections import Counter, defaultdict
import json

from archive import index
from controls import (ROOT, atomic_json, build_messages, build_payload, check_only_text_changes,
                      digest, file_hash, load_protocol, read_json, require, sanitized_passages, text_hash)
from sr_control import AUDIT, OUTPUT


LIVE_ANALYSIS = OUTPUT / "live_analysis"
PAIRED = LIVE_ANALYSIS / "paired_analysis.json"
TRACE = OUTPUT / "fact_trace"
PREWRITING = "\n<prewriting_material>\n{}\n</prewriting_material>"
ANNOTATIONS = tuple(ROOT / "data/annotations" / f"sr_fact_trace_{span}.json"
                    for span in ("01_16", "18_23", "24_31", "32_40"))
PATHS = {
    "gain": {"correct": "plan_carried_through", "partial": "writer_completed_partial",
             "incorrect": "writer_corrected_plan", "absent": "writer_supplied"},
    "loss": {"correct": "writer_not_adopted", "partial": "planner_missing",
             "incorrect": "planner_wrong", "absent": "planner_missing"},
}


def pair_key(row):
    return row["qid"], row["model"], row["seed"]


def frozen_stage(meta, role, arm):
    path = ROOT / meta["stage_path"]
    require(path.resolve().is_relative_to(ROOT.resolve()), f"Stage path outside v31: {path}")
    stage = read_json(path)
    expected = {k: v for k, v in stage.items() if k != "record_sha256"}
    require(stage["record_sha256"] == digest(expected) and stage["stage_key"] == meta["stage_key"]
            and stage["stage"] == role and stage["branch"] == arm and stage["status"] == "success"
            and stage["request_sha256"] == meta["request_sha256"] == digest(stage["request"])
            and stage["text_sha256"] == meta["text_sha256"] == text_hash(stage["final_text"]),
            f"Frozen stage or hash mismatch: {path}")
    return stage


def writer_grade(answer, fact_id):
    labels = {key for key in ("correct", "partial", "omitted") if fact_id in answer["judgment"][key]}
    require(len(labels) == 1, (answer["stage_path"], fact_id))
    return labels.pop()


def collect(numbers=None):
    stored = read_json(PAIRED)
    audit = index(read_json(AUDIT), lambda q: q["qid"])
    global_questions = index(stored["questions"], lambda q: q["qid"])
    meta = index(stored["generation"]["pairs"], pair_key)
    answers = index(stored["answers"], lambda a: (*pair_key(a), a["arm"]))
    pairs = index(stored["pairs"], pair_key)
    require(len(audit) == len(global_questions) == 40 and len(meta) == len(pairs) == 160 and len(answers) == 320,
            "Frozen live SR–R roster changed")
    require(set(audit) == set(global_questions) and set(pairs) == set(meta), "Question or pair roster mismatch")
    choices = {q["number"] for q in global_questions.values()}
    require(not numbers or numbers <= choices, "Unknown frozen question number")
    forum = {}
    seen = Counter()
    protocol = load_protocol()
    for key, pair in pairs.items():
        qid, model, seed = key
        number = pair["number"]
        if numbers and number not in numbers:
            continue
        question = global_questions[qid]
        baseline = audit[qid]
        require(question["number"] == baseline["number"] == number
                and question["question"] == baseline["question"]
                and question["reference"] == baseline["reference"], f"Frozen rubric changed: {qid}")
        facts = index(baseline["facts"], lambda f: f["id"])
        relevant = {
            tag: [fact_id for fact_id in pair["quality"][field] if facts[fact_id]["kind"] == "core"]
            for tag, field in (("gain", "added"), ("loss", "lost"))
        }
        require(len(relevant["gain"]) == pair["quality"]["added_core"]
                and len(relevant["loss"]) == pair["quality"]["lost_core"], key)
        detailed = meta[key]
        require(pair["disposition"] == detailed["disposition"] == "plan_used"
                and pair["timing_group"] == "same_batch" and detailed["paired_usable"],
                f"Unexpected gate or timing for {key}")
        r_answer, sr_answer = [answers[(*key, arm)] for arm in ("R", "SR")]
        core = {fact_id for fact_id, fact in facts.items() if fact["kind"] == "core"}
        r_core, sr_core = [core.intersection(answer["judgment"]["correct"]) for answer in (r_answer, sr_answer)]
        require(set(relevant["gain"]) == sr_core - r_core and set(relevant["loss"]) == r_core - sr_core,
                f"Stored fact changes differ from frozen blind judgments: {key}")
        plan_stage = frozen_stage(detailed["planner"], "planner", "SR")
        r_stage, sr_stage = [frozen_stage(answer, "writer", arm)
                             for answer, arm in ((r_answer, "R"), (sr_answer, "SR"))]
        require(r_stage["final_text"] == r_answer["text"] and sr_stage["final_text"] == sr_answer["text"]
                and sr_stage["parent_stage_keys"] == [plan_stage["stage_key"]]
                and not r_stage["parent_stage_keys"], f"Writer/Planner lineage mismatch: {key}")
        passages = baseline["passages"]
        refs = sanitized_passages(passages)
        require([p["id"] for p in refs] == detailed["retrieved_ids"] == pair["retrieved_ids"],
                f"Top-3 identifiers differ: {key}")
        protocol["model"]["id"] = model
        expected = {
            role: build_payload(protocol, role, seed,
                                build_messages(protocol, role, question["question"], refs))
            for role in ("planner", "writer")
        }
        require(plan_stage["request"] == expected["planner"] and r_stage["request"] == expected["writer"],
                f"Question or top-3 request changed: {key}")
        check_only_text_changes(r_stage["request"], sr_stage["request"], PREWRITING.format("(none)"),
                                PREWRITING.format(plan_stage["final_text"]), key)
        if not any(relevant.values()):
            continue
        plan = json.loads(plan_stage["final_text"])
        group = forum.setdefault(number, dict(
            number=number, qid=qid, question=question["question"], reference=question["reference"],
            note=question.get("note"), passages=passages, pairs=[],
        ))
        events = []
        for tag, ids in relevant.items():
            for fact_id in ids:
                old, new = [writer_grade(a, fact_id) for a in (r_answer, sr_answer)]
                require((old == "correct") == (tag == "loss")
                        and (new == "correct") == (tag == "gain"), (key, fact_id, tag))
                event_id = "|".join((number, model, str(seed), tag, fact_id))
                events.append(dict(event_id=event_id, direction=tag, fact=facts[fact_id],
                                   r_grade=old, sr_grade=new))
                seen[tag] += 1
        group["pairs"].append(dict(model=model, seed=seed, planner=plan, events=events,
                                   stage_paths={"planner": detailed["planner"]["stage_path"],
                                                "R": r_answer["stage_path"], "SR": sr_answer["stage_path"]},
                                   R=r_answer["text"], SR=sr_answer["text"]))
    if numbers is None:
        require(seen == {"gain": 21, "loss": 48}, f"Frozen event roster changed: {seen}")
    return [forum[q] for q in sorted(forum)]


def plan_fields(plan):
    yield {"field": "target", "index": None, "text": plan["target"], "source_ids": []}
    yield {"field": "requested_attribute", "index": None,
           "text": plan["requested_attribute"], "source_ids": []}
    for i, point in enumerate(plan["answer_points"], 1):
        yield {"field": "answer_points", "index": i, "text": point["point"], "source_ids": point["source"]}
    for i, line in enumerate(plan["unresolved"], 1):
        yield {"field": "unresolved", "index": i, "text": line, "source_ids": []}


def plan_links(planner, quotes):
    fields = list(plan_fields(planner))
    out = []
    for quote in quotes:
        require(isinstance(quote, str) and quote.strip(), "Empty Planner quote")
        matches = [{k: v for k, v in field.items() if k != "text"}
                   for field in fields if quote in field["text"]]
        require(matches, ("Planner excerpt does not occur verbatim", quote))
        out.append(dict(quote=quote, locations=matches))
    return out


def check_review(review, question, pair, event):
    key = event["event_id"]
    plan_status, support_status = review["plan_status"], review["evidence_status"]
    require(plan_status in PATHS[event["direction"]] and support_status in {"full", "partial", "none"},
            f"Unknown trace status: {key}")
    evidence_by_rank = {p["rank"]: p for p in question["passages"]}
    evidence = []
    for item in review["evidence_quotes"]:
        passage = evidence_by_rank[item["rank"]]
        quote = item["quote"]
        require(isinstance(quote, str) and quote.strip()
                and (quote in passage["text"] or quote in passage["title"]), (key, passage["id"], quote))
        evidence.append(dict(rank=passage["rank"], passage_id=passage["id"], quote=quote))
    require(support_status == "none" or evidence, f"Supported fact needs a source excerpt: {key}")
    planning = plan_links(pair["planner"], review["plan_quotes"])
    require(plan_status == "absent" or planning, f"Nonempty planning evidence required: {key}")
    if plan_status in ("correct", "incorrect"):
        require(any(p["field"] == "answer_points" for item in planning for p in item["locations"]),
                f"A planned claim must appear in answer_points: {key}")
    for arm in ("R", "SR"):
        quote = review[f"{arm.lower()}_quote"]
        require(isinstance(quote, str) and (not quote or quote in pair[arm]), (key, arm, quote))
        if event[f"{arm.lower()}_grade"] == "correct":
            require(quote.strip(), (key, arm, "Fully covered arm needs a supporting excerpt"))
    conflict = review["conflicting_arm"]
    require(conflict is None or (conflict in ("R", "SR") and review[f"{conflict.lower()}_quote"].strip()), key)
    require(isinstance(review["note"], str) and review["note"].strip(), f"Missing reviewer rationale: {key}")
    old_support = event["fact"]["support"]
    old_strength = ("full" if any(r["extent"] == "full" for r in old_support)
                    else "partial" if old_support else "none")
    return dict(evidence_status=support_status, evidence_links=evidence, earlier_evidence_status=old_strength,
                plan_status=plan_status, plan_links=planning, path=PATHS[event["direction"]][plan_status],
                r_quote=review["r_quote"], sr_quote=review["sr_quote"], conflicting_arm=conflict, note=review["note"])


def summarize(questions):
    counts = {name: defaultdict(Counter) for name in PATHS}
    fact_ids, pair_ids, question_ids = defaultdict(set), defaultdict(set), defaultdict(set)
    support_disagreements = []
    for question in questions:
        number = question["number"]
        for pair in question["pairs"]:
            for event in pair["events"]:
                tag = event["direction"]
                analysis = event["trace"]
                fact_ids[tag].add((number, event["fact"]["id"]))
                pair_ids[tag].add((number, pair["model"], pair["seed"]))
                question_ids[tag].add(number)
                counts[tag]["path"][analysis["path"]] += 1
                counts[tag]["evidence"][analysis["evidence_status"]] += 1
                counts[tag]["planner"][analysis["plan_status"]] += 1
                counts[tag][f"evidence_for_{analysis['path']}"][analysis["evidence_status"]] += 1
                counts[tag][f"paths_{pair['model']}"][analysis["path"]] += 1
                counts[tag]["other_arm_grade"][event["r_grade"] if tag == "gain" else event["sr_grade"]] += 1
                counts[tag]["other_arm_explicit_conflict"][str(bool(analysis["conflicting_arm"])).lower()] += 1
                if analysis["earlier_evidence_status"] != analysis["evidence_status"]:
                    support_disagreements.append(event["event_id"])
    return dict(by_direction={name: dict(events=sum(stats["path"].values()), facts=len(fact_ids[name]),
                                         pairs=len(pair_ids[name]), questions=len(question_ids[name]), **stats)
                              for name, stats in counts.items()},
                questions_with_changes=len(questions),
                pairs_with_changes=len(pair_ids["gain"] | pair_ids["loss"]),
                core_facts_changed=len(fact_ids["gain"] | fact_ids["loss"]),
                earlier_evidence_status_disagreements=support_disagreements)


def analyze():
    from sr_fact_trace_html import render

    questions = collect()
    notes = index((r for path in ANNOTATIONS for r in read_json(path)), lambda r: r["event_id"])
    events = {e["event_id"] for q in questions for p in q["pairs"] for e in p["events"]}
    require(set(notes) == events and len(events) == 69, "Trace annotations differ from the frozen 69-change roster")
    for q in questions:
        for p in q["pairs"]:
            for event in p["events"]:
                event["trace"] = check_review(notes[event["event_id"]], q, p, event)
    checked = summarize(questions)
    checked.update(archived_pairs=160, unchanged_review_baseline=True, api_submissions=0,
                   input_file_sha256={p.relative_to(ROOT).as_posix(): file_hash(p)
                                      for p in (PAIRED, AUDIT, *ANNOTATIONS)})
    atomic_json(TRACE / "audit.json", questions)
    atomic_json(TRACE / "summary.json", checked)
    (TRACE / "FACT_TRACE_ZH.html").write_text(render(questions, checked), encoding="utf-8")
    print("Verified and traced 21 core-fact gains and 48 losses with excerpt and stage hashes.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--view", nargs="+", metavar="NUMBER", help="Inspect frozen facts, passages and paired stages")
    mode.add_argument("--analyze", action="store_true", help="Verify annotations and regenerate the fact audit")
    args = parser.parse_args()
    if args.view:
        print(json.dumps(collect({n.zfill(2) for n in args.view}), ensure_ascii=False, indent=2))
    else:
        analyze()


if __name__ == "__main__":
    main()
