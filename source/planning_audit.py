"""Audit paired ASQA initial drafts in the original Qwen B3 archive."""

import argparse
from collections import Counter
from copy import deepcopy
import json
import re

from prepare import B3, NEW, ROOT, read, save, sha


ARCHIVE = B3 / "runs/test20_two_seeds"
ANNOTATIONS = ROOT / "data/annotations"
RESULTS = ROOT / "results/planning"
CONTRASTS = {"S-D": ("P", "D"), "SR-R": ("RP", "R")}
CONDITIONS = ("D", "P", "R", "RP")
BLIND_LABELS = "ABCDEFGH"
PLAN_BLOCK = re.compile(r"(<prewriting_material>\n)(.*?)(\n</prewriting_material>)", re.S)
ERROR_TRACES = ANNOTATIONS / "planning_error_traces.json"


def archive():
    design = read(NEW / "data/design.json")
    ids = design["original_ids"]["ASQA"]
    model = design["models"][0]
    seeds = design["seeds"]
    tasks = {row["task_id"]: row for line in (B3 / "data/tasks.jsonl").read_text(encoding="utf-8-sig").splitlines()
             if (row := json.loads(line))["task_id"] in ids}
    matching = [row for row in read(ARCHIVE / "outputs.json") if row["condition"] in CONDITIONS]
    outputs = {(row["task_id"], row["seed"], row["condition"]): row for row in matching}
    assert len(ids) == len(set(ids)) == len(tasks) == 20
    assert seeds == [1729, 2718]
    assert set(outputs) == {(qid, seed, arm) for qid in ids for seed in seeds for arm in CONDITIONS}
    assert len(matching) == len(outputs) == 160
    return ids, model, seeds, tasks, outputs


def blinded_outputs(qid, seeds, outputs):
    items = sorted((sha(f"B31-plan-initial-v1|{qid}|{seed}|{arm}"), seed, arm)
                   for seed in seeds for arm in CONDITIONS)
    return {label: outputs[qid, seed, arm] for label, (_, seed, arm) in zip(BLIND_LABELS, items, strict=True)}


def view(number, ids, seeds, tasks, outputs):
    qid = ids[number - 1]
    task = tasks[qid]
    print(f"{number:02d}. {task['question']}\nREFERENCE: {task['human_text']}")
    for pair in task["qa_pairs"]:
        print(f"  - {pair['question']} => {' / '.join(pair['short_answers'])}")
    print()
    for label, row in blinded_outputs(qid, seeds, outputs).items():
        print(f"{label}: {row['final_text']}")


def stage(stage_key):
    row = read(ARCHIVE / "stages" / f"{stage_key}.json")
    assert row["stage_key"] == stage_key and row["status"] == "success"
    assert sha(row["final_text"]) == row["text_sha256"]
    return row


def verified_draft(row, model):
    draft = stage(row["draft_stage_key"])
    assert row["split"] == "test" and row["generation_status"] == "success"
    assert draft["stage"] == "writer" and draft["branch"] == row["condition"]
    assert draft["task_id"] == row["task_id"] and draft["seed"] == row["seed"]
    assert row["text_sha256"] == row["draft_text_sha256"] == draft["text_sha256"]
    assert row["final_text"] == draft["final_text"]
    request = deepcopy(draft["request"])
    assert request["model"] == model and request["seed"] == row["seed"]
    text = request["messages"][-1]["content"]
    prewriting = PLAN_BLOCK.search(text)
    assert prewriting is not None
    plan = None
    if row["condition"] in {"P", "RP"}:
        plan = stage(row["plan_stage_key"])
        assert plan["stage"] == "planner" and plan["branch"] == row["condition"]
        assert plan["task_id"] == row["task_id"] and plan["seed"] == row["seed"]
        assert draft["parent_stage_keys"] == [plan["stage_key"]]
        assert row["plan_text_sha256"] == plan["text_sha256"]
        assert prewriting[2] == plan["final_text"]
    else:
        assert row["plan_stage_key"] is None and draft["parent_stage_keys"] == []
        assert prewriting[2] == "(none)"
    request["messages"][-1]["content"] = text[:prewriting.start(2)] + "(none)" + text[prewriting.end(2):]
    return request, plan


def annotate_pairs(ids, model, seeds, tasks, outputs):
    entries = [row for path in sorted(ANNOTATIONS.glob("planning-qwen-*.json")) for row in read(path)]
    annotations = {str(row["number"]).zfill(2): row for row in entries}
    assert len(entries) == len(annotations) == len(ids), "Missing or duplicate quality annotations"
    drafts = {key: verified_draft(row, model) for key, row in outputs.items()}
    pairs, questions = [], []
    for number, qid in enumerate(ids, 1):
        annotation = annotations[f"{number:02d}"]
        answers = annotation["answers"]
        assert set(answers) == set(BLIND_LABELS)
        fact_rows = annotation["facts"]
        facts = {fact["id"]: fact for fact in fact_rows}
        assert facts and len(facts) == len(fact_rows)
        assert all(fact.get("kind", "core") in {"core", "supplement"} for fact in fact_rows)
        blind = blinded_outputs(qid, seeds, outputs)
        labels = {(row["seed"], row["condition"]): label for label, row in blind.items()}
        questions.append({"number": number, "task_id": qid, "question": tasks[qid]["question"],
                          "reference": tasks[qid]["human_text"], "facts": fact_rows,
                          "note": annotation.get("note", ""),
                          "drafts": [{"blind_label": label, "seed": row["seed"], "condition": row["condition"],
                                      "draft_stage_key": row["draft_stage_key"], "text_sha256": row["text_sha256"],
                                      "draft_text": row["final_text"], **answers[label]} for label, row in blind.items()]})
        for answer in answers.values():
            claimed = set(answer["correct"])
            partial = set(answer.get("partial", []))
            assert claimed | partial <= set(facts) and not claimed & partial
            assert len(answer["errors"]) == len(set(answer["errors"]))
        for seed in seeds:
            for name, (with_plan, base) in CONTRASTS.items():
                keys = ((qid, seed, with_plan), (qid, seed, base))
                assert drafts[keys[0]][0] == drafts[keys[1]][0], keys
                planned_draft, baseline_draft = (outputs[key] for key in keys)
                plan = drafts[keys[0]][1]
                assert planned_draft["retrieved_doc_ids"] == baseline_draft["retrieved_doc_ids"]
                planned_label, base_label = labels[seed, with_plan], labels[seed, base]
                planned, baseline = answers[planned_label], answers[base_label]
                a, b = set(planned["correct"]), set(baseline["correct"])
                e, f = set(planned["errors"]), set(baseline["errors"])
                pairs.append({"number": number, "task_id": qid, "seed": seed, "contrast": name,
                              "archive_pair": f"{with_plan}-{base}", "planned_label": planned_label,
                              "baseline_label": base_label,
                              "plan_stage_key": plan["stage_key"], "plan_text_sha256": plan["text_sha256"],
                              "plan_text": plan["final_text"],
                              "added_core": sorted(i for i in a-b if facts[i].get("kind", "core") == "core"),
                              "lost_core": sorted(i for i in b-a if facts[i].get("kind", "core") == "core"),
                              "added_supplement": sorted(i for i in a-b if facts[i].get("kind") == "supplement"),
                              "lost_supplement": sorted(i for i in b-a if facts[i].get("kind") == "supplement"),
                              "new_errors": sorted(e-f), "removed_errors": sorted(f-e)})
    return pairs, questions


def verify_error_traces(pairs):
    traces = read(ERROR_TRACES)
    indexed = {(r["number"], r["seed"], r["contrast"], r["error"]): r for r in traces}
    expected = {(r["number"], r["seed"], r["contrast"], error) for r in pairs for error in r["new_errors"]}
    assert len(indexed) == len(traces) and set(indexed) == expected
    for pair in pairs:
        pair_traces = []
        for error in pair["new_errors"]:
            item = indexed[pair["number"], pair["seed"], pair["contrast"], error]
            assert item["plan_presence"] in {"explicit", "partial", "absent"}
            quote = item["plan_quote"]
            assert quote or item["plan_presence"] == "absent"
            assert not quote or quote in pair["plan_text"]
            pair_traces.append(item)
        pair["new_error_traces"] = pair_traces


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--view", type=int, choices=range(1, 21), metavar="NUMBER", help="print one anonymous question")
    args = parser.parse_args()
    ids, model, seeds, tasks, outputs = archive()
    if args.view:
        view(args.view, ids, seeds, tasks, outputs)
        return
    pairs, questions = annotate_pairs(ids, model, seeds, tasks, outputs)
    verify_error_traces(pairs)
    fields = ("added_core", "lost_core", "added_supplement", "lost_supplement", "new_errors", "removed_errors")
    summaries = {}
    for contrast in CONTRASTS:
        block = [pair for pair in pairs if pair["contrast"] == contrast]
        totals = Counter()
        for pair in block:
            for field in fields:
                totals[field] += len(pair[field])
                totals[f"pairs_with_{field}"] += bool(pair[field])
            totals.update(f"new_error_plan_{item['plan_presence']}" for item in pair["new_error_traces"])
        summaries[contrast] = {"pairs": len(block), **totals}
    save(RESULTS / "asqa_qwen20.json", {"domain": "ASQA", "model": model, "seeds": seeds,
         "archive": "ai-text-detection-v3/runs/test20_two_seeds", "writer_requests_verified": len(outputs),
         "matched_pairs_verified": len(pairs), "summary": summaries, "pairs": pairs, "questions": questions})
    print(json.dumps(summaries, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
