"""Rebuild blinded review packets using the frozen B3 LFRQA cohort."""
import argparse
import hashlib
import json
from pathlib import Path
import string

ROOT = Path(__file__).resolve().parents[1]
B3 = ROOT.parent / "ai-text-detection-v3"
OLD = B3 / "formal/module_transfer"
NEW = B3 / "formal/module_transfer_40"
BASE = B3 / "analysis/d_cross_domain"
BLIND = ROOT / "data/blind"
LINK_ONLY = {5, 31}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def prepare(view=None):
    design = read(NEW / "data/design.json")
    ids = design["original_ids"]["LFRQA"] + design["new_ids"]["LFRQA"]
    reference = {r["qid"]: r for line in (BASE / "technology.jsonl").read_text(encoding="utf-8-sig").splitlines()
                 if (r := json.loads(line))["qid"] in ids}
    baseline = read(BASE / "scores.json")["rows"]
    direct = {(r["task_id"], r["model"], r["seed"]): r["text"] for r in baseline
              if r["domain"] == "LFRQA" and r["model"] != "human"}
    manifest = []
    for ordinal, qid in enumerate(ids, 1):
        num = f"{ordinal:02d}"
        if view and num != view[0]:
            continue
        archive = OLD if ordinal <= 20 else NEW
        ref = reference[qid]
        passages = read(archive / "data/lfrqa_retrieval.json")["passages"][qid]
        assert [p["rank"] for p in passages] == [1, 2, 3]
        evidence = {"number": num, "question": ref["question"], "reference": ref["answer"],
                    "passages": [p["text"] for p in passages]}
        if view and view[1] == "evidence":
            print(json.dumps(evidence, ensure_ascii=False, indent=2))
            return
        candidate = []
        for model in design["models"]:
            for seed in design["seeds"]:
                for cond in ("D", "S", "R"):
                    if archive == OLD and cond == "D":
                        body = direct[qid, model, seed]
                    else:
                        path = archive / "results/generation/LFRQA" / model / cond / f"{qid}_{seed}" / "output.json"
                        row = read(path)
                        body = row["final_text"]
                        assert sha(body) == row["text_sha256"]
                        if cond == "R":
                            assert row["retrieved_ids"] == [p["id"] for p in passages]
                    sort_key = sha(f"B31-anonymous-v1|{qid}|{model}|{seed}|{cond}")
                    candidate.append((sort_key, body, model, seed, cond))
        answers = {}
        gold = set(map(str, ref["gold_doc_ids"]))
        for letter, (_, body, model, seed, cond) in zip(string.ascii_uppercase, sorted(candidate)):
            answers[letter] = body
            manifest.append(dict(number=num, qid=qid, model=model, seed=seed, condition=cond,
                                 blind=letter, sha256=sha(body), gold_hit=any(str(p["pid"]) in gold for p in passages)))
        assert len(answers) == 12
        if view:
            print(json.dumps(answers, ensure_ascii=False, indent=2))
            return
        for kind, payload in (("evidence", evidence), ("answers", answers)):
            if ordinal in LINK_ONLY:
                payload = {"number": num, "question": ref["question"],
                           "read_from_existing_archive": f"prepare.py --view {num} {kind}"}
            save(BLIND / f"{num}.{kind}.json", payload)
    assert len(manifest) == 480 and len(set(ids)) == 40
    assert sum(r["gold_hit"] for r in manifest) == 120
    save(ROOT / "data/key.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--view", nargs=2, metavar=("NUMBER", "evidence/answers"))
    args = parser.parse_args()
    if args.view and (args.view[1] not in ("answers", "evidence") or args.view[0] not in {f"{i:02d}" for i in range(1,41)}):
        parser.error("use a two-digit question number and evidence or answers")
    prepare(args.view)
