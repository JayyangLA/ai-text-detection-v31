"""Read and tie frozen LFRQA generation, evidence and primary detector views."""
from itertools import product
import json
import math
import os
import sys
from pathlib import Path

from prepare import B3, BASE, NEW, OLD, ROOT, read, sha

sys.path.insert(0, str(B3 / "source"))
from project import file_sha, load_config as load_frozen_config
from workflow import build_messages, build_payload, digest, sanitized_passages


DETECTORS = ("fast_gpt2", "desklib", "roberta", "superannotate", "radar", "mage")
CONDITIONS = ("D", "S", "R")


def load_config():
    config = load_frozen_config()
    assets = Path(os.environ.get("V31_ASSETS", ROOT / "assets")).resolve()
    for name, model in config["models"].items():
        model["path"] = str(assets / "models" / name)
    config["detection"]["dependency_path"] = str(assets / "python_deps")
    config["detection"]["nltk_data_path"] = str(assets / "nltk_data")
    config["detection"]["device"] = os.environ.get("V31_DEVICE", config["detection"]["device"])
    return config


def load_view_tokenizer(config):
    from transformers import AutoTokenizer

    key = config["detection"]["tokenizer_asset"]
    model = config["models"][key]
    assets = Path(model["path"])
    # The archive only tokenizes text. Full inference verifies model weights separately.
    bundled = B3 / "tokenizers" / key
    path = assets if (assets / "tokenizer.json").exists() else bundled
    for name, digest in model["sha256"].items():
        if Path(name).suffix not in {".bin", ".safetensors"}:
            require((path / name).is_file() and file_sha(path / name) == digest,
                    f"Missing or changed tokenizer asset: {path / name}")
    return AutoTokenizer.from_pretrained(path, local_files_only=True)


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def source_path(path):
    # Preserve the labels saved in frozen verification files.
    if path.is_relative_to(B3):
        return "ai-text-detection-v3/" + path.relative_to(B3).as_posix()
    return "ai-text-detection-v31/" + path.relative_to(ROOT).as_posix()


def archived_path(label):
    prefix, _, relative = label.partition("/")
    # Older exports recorded directory aliases in their provenance keys.
    roots = {
        "ai-text-detection-v3": B3,
        "route_b3": B3,
        "reference": B3,
        "ai-text-detection-v31": ROOT,
        "route_b31": ROOT,
    }
    if prefix not in roots or not relative:
        raise ValueError(f"Unknown archive path: {label}")
    base = roots[prefix]
    path = (base / relative).resolve()
    if not path.is_relative_to(base):
        raise ValueError(f"Archive path leaves its root: {label}")
    return path


def index(rows, key):
    result = {}
    for row in rows:
        identity = key(row)
        require(identity not in result, f"Duplicate archive key {identity}")
        result[identity] = row
    return result


def row_key(row):
    return row["task_id"], row["model"], row["seed"], row["condition"]


def read_stage(job, key):
    stage_path = job / "stages" / f"{key}.json"
    row = read(stage_path)
    require(row["stage_key"] == key and row["request_sha256"] == digest(row["request"]),
            stage_path)
    require(row["record_sha256"] == digest({k: v for k, v in row.items() if k != "record_sha256"}),
            stage_path)
    require(row["text_sha256"] == sha(row["final_text"]) and row["status"] == "success",
            stage_path)
    return row


def direct_original(qid, model, seed, direct, question, protocol):
    path = BASE / "responses" / f"LFRQA_{model}_{qid}_{seed}.json"
    response = read(path)
    choice = response["response"]["choices"][0]
    expected = build_payload(protocol, "writer", seed,
                             build_messages(protocol, "writer", question, []))
    require(response["payload"] == expected and response["response"]["model"] == model
            and (response["domain"], response["task_id"], response["model"], response["seed"])
            == ("LFRQA", qid, model, seed)
            and choice["message"]["content"] == direct["text"], path)
    return choice["message"]["content"], [], path, None


def generated(archive, qid, model, seed, condition, question, passages, protocol):
    path = archive / "results/generation/LFRQA" / model / condition / f"{qid}_{seed}"
    row = read(path / "output.json")
    require(row["domain"] == "LFRQA" and row_key(row) == (qid, model, seed, condition), path)
    references = sanitized_passages(passages) if condition == "R" else []
    ids = [p["id"] for p in references]
    require(ids == row["retrieved_ids"], path)
    stages = [read_stage(path, k) for k in row["stage_keys"]]
    require([s["stage"] for s in stages] == (["planner", "writer"] if condition == "S" else ["writer"]),
            path)
    plan = stages[0] if condition == "S" else None
    writer = stages[-1]
    for stage in stages:
        require((stage["task_id"], stage["seed"], stage["branch"], stage["split"])
                == (qid, seed, condition, "test"), path)
    if plan:
        expected_plan = build_payload(protocol, "planner", seed,
                                      build_messages(protocol, "planner", question, references))
        require(plan["request"] == expected_plan and not plan["parent_stage_keys"], path)
    messages = build_messages(protocol, "writer", question, references,
                              plan=plan["final_text"] if plan else None)
    require(writer["request"] == build_payload(protocol, "writer", seed, messages)
            and writer["parent_stage_keys"] == ([plan["stage_key"]] if plan else []), path)
    require(writer["final_text"] == row["final_text"] and writer["text_sha256"] == row["text_sha256"]
            and writer["finish_reason"] == row["finish_reason"], path)
    return row["final_text"], ids, path / "output.json", row.get("validation")


def primary_view(tokenizer, config, text):
    tokens = tokenizer.encode(text, add_special_tokens=False)
    settings = config["detection"]
    require(len(tokens) >= settings["minimum_gpt2_tokens"], "Answer is shorter than the primary-view minimum")
    return tokenizer.decode(tokens[:settings["primary_max_gpt2_tokens"]],
                            clean_up_tokenization_spaces=False), len(tokens)


def load_archive():
    design_path = NEW / "data/design.json"
    comparison_path = NEW / "results/comparison.json"
    base_path = BASE / "scores.json"
    protocol_path = B3 / "source/protocol.json"
    references_path = BASE / "technology.jsonl"
    inputs = [design_path, comparison_path, base_path, protocol_path, references_path]
    design, comparison, base = map(read, (design_path, comparison_path, base_path))
    previous_path = OLD / "results/comparison.json"
    require(digest(design) == comparison["design_sha256"]
            and digest(read(previous_path)) == comparison["reference_input_sha256"],
            comparison_path)
    inputs.append(previous_path)
    require(file_sha(protocol_path) == design["protocol_sha256"], protocol_path)
    require(base["view"] == "primary" and file_sha(BASE / "design.json") == base["design_sha256"],
            base_path)
    original_design = read(BASE / "design.json")
    inputs.append(BASE / "design.json")
    require(set(comparison["results"]) == set(DETECTORS), comparison_path)
    protocol = read(protocol_path)
    old_ids, new_ids = [design[k]["LFRQA"] for k in ("original_ids", "new_ids")]
    ids = old_ids + new_ids
    require(len(old_ids) == len(new_ids) == 20 and len(set(ids)) == 40, "Unexpected LFRQA cohorts")
    require(design["seeds"] == [1729, 2718] and len(set(design["models"])) == 2, design_path)
    references = index(
        (json.loads(line) for line in references_path.read_text(encoding="utf-8-sig").splitlines()),
        lambda row: row["qid"],
    )
    frozen_rows = [row for row in base["rows"] if row["domain"] == "LFRQA"]
    base_d = index((row for row in frozen_rows if row["model"] != "human"),
                   lambda row: (row["task_id"], row["model"], row["seed"]))
    require(set(base_d) == set(product(old_ids, design["models"], design["seeds"])), base_path)
    human = index((row for row in frozen_rows if row["model"] == "human"),
                  lambda row: (row["split"], row["task_id"]))
    require(len(human) == 200 and all(("test", qid) in human for qid in ids), base_path)

    evidence, scored = {}, {}
    config = load_config()
    config_sha = file_sha(B3 / "config.json")
    scorer_sha = file_sha(B3 / "source/native_backends.py")
    for archive, qids in ((OLD, old_ids), (NEW, new_ids)):
        path = archive / "data/lfrqa_retrieval.json"
        inputs.append(path)
        retrieval = read(path)
        data = retrieval["passages"]
        require(set(data) == set(qids)
                and retrieval["questions_sha256"] == digest({q: references[q]["question"] for q in qids}),
                path)
        evidence.update(data)
        expected = set(product(qids, design["models"], design["seeds"],
                               ("S", "R") if archive == OLD else CONDITIONS))
        for detector in DETECTORS:
            path = archive / "results/scores" / f"{detector}.json"
            inputs.append(path)
            bundle = read(path)
            require(bundle["detector"] == detector and bundle["config_sha256"] == config_sha
                    and bundle["scorer_sha256"] == scorer_sha, path)
            selected = index((row for row in bundle["rows"] if row["domain"] == "LFRQA"
                              and row["condition"] in CONDITIONS), row_key)
            require(set(selected) == expected, path)
            scored[archive, detector] = selected

    tokenizer = load_view_tokenizer(config)
    questions = []
    for ordinal, qid in enumerate(ids, 1):
        archive = OLD if ordinal <= 20 else NEW
        ref = references[qid]
        body = ref["question"]
        question_design = original_design["questions"] if archive == OLD else design["questions"]["LFRQA"]
        require(body == question_design[qid], qid)
        passages = evidence[qid]
        require([p["rank"] for p in passages] == [1, 2, 3]
                and len({p["id"] for p in passages}) == 3, qid)
        for p in passages:
            require(p["text_sha256"] == sha(p["text"])
                    and p["id"] == f"lotte-tech-test-{p['pid']}-{p['chunk']}", p["id"])
        gold = set(map(str, ref["gold_doc_ids"]))
        hits = [p["id"] for p in passages if str(p["pid"]) in gold]
        answers = []
        for model, seed, condition in product(design["models"], design["seeds"], CONDITIONS):
            protocol["model"]["id"] = model
            key = qid, model, seed, condition
            original_d = archive == OLD and condition == "D"
            if original_d:
                row = base_d[qid, model, seed]
                text, rids, path, validation = direct_original(qid, model, seed, row, body, protocol)
            else:
                text, rids, path, validation = generated(
                    archive, qid, model, seed, condition, body, passages, protocol)
            primary, tokens = primary_view(tokenizer, config, text)
            score = {}
            for detector in DETECTORS:
                if original_d:
                    require(row["view"] == primary, path)
                    raw = row["scores"][detector]
                else:
                    score_row = scored[archive, detector][key]
                    require(score_row["text_sha256"] == sha(text)
                            and score_row["primary_sha256"] == sha(primary)
                            and score_row["primary_text"] == primary
                            and score_row["full_gpt2_tokens"] == tokens, (detector, key))
                    raw = score_row["score"]
                require(math.isfinite(raw), (detector, key))
                score[detector] = raw
            answers.append(dict(model=model, seed=seed, condition=condition, path=source_path(path),
                                text_sha256=sha(text), primary_sha256=sha(primary), primary_tokens=tokens,
                                scores=score, retrieved_ids=rids, validation=validation))
        ordered = sorted(answers, key=lambda a: sha(
            f"B31-anonymous-v1|{qid}|{a['model']}|{a['seed']}|{a['condition']}"))
        for letter, row in zip("ABCDEFGHIJKL", ordered, strict=True):
            row["blind"] = letter
        questions.append(dict(number=f"{ordinal:02}", qid=qid, question=body,
                              reference=ref["answer"], gold_doc_ids=ref["gold_doc_ids"],
                              gold_passage_ids=hits, passages=passages, answers=answers))
    require([sum(bool(q["gold_passage_ids"]) for q in questions[j:j+20]) for j in (0, 20)]
            == [5, 5], "Gold-document hits drifted")
    verification = dict(questions=len(questions), passages=sum(len(q["passages"]) for q in questions),
                        answers=sum(len(q["answers"]) for q in questions), scores=480 * len(DETECTORS),
                        r_requests=160, gold_doc_hit=10,
                        archive_file_sha256={source_path(p): file_sha(p) for p in inputs})
    return design, comparison, questions, human, verification
