"""Rebuild and verify exact B3 inputs for two B31 paired controls."""

import argparse
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
B3 = ROOT.parent / "ai-text-detection-v3"
TRANSFER = B3 / "formal/module_transfer"
EXPANSION = B3 / "formal/module_transfer_40"
D_ONLY = B3 / "analysis/d_cross_domain"
CONTROL_DATA = ROOT / "data/controls"
RESULTS = ROOT / "results/controls"
sys.dont_write_bytecode = True
sys.path.insert(0, str(B3 / "source"))

from workflow import (RunStore, StageClient, atomic_json, build_messages, build_payload,
                      digest, load_protocol, read_json, read_jsonl, reference_block,
                      review_tools, sanitized_passages)


def require(result, message):
    if not result:
        raise ValueError(message)


def text_hash(text):
    return digest(text.encode("utf-8"))


def file_hash(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def relative(path):
    return path.relative_to(B3).as_posix()


def archive_path(archive, model, condition, qid, seed):
    return archive / "results/generation/LFRQA" / model / condition / f"{qid}_{seed}"


def freeze_r_sources():
    """Extract exact 100-word chunks from the read-only B3 LoTTE shards."""
    import pyarrow.parquet as pq

    cases = read_json(CONTROL_DATA / "r_design.json")
    pids = {case["pid"] for case in cases}
    qids = {case["qid"] for case in cases}
    reference = {row["qid"]: row["gold_doc_ids"] for row in
                 read_jsonl(D_ONLY / "technology.jsonl") if row["qid"] in qids}
    require(len(qids) == len(cases), "R control requires unique question IDs")
    old = read_json(TRANSFER / "data/lfrqa_retrieval.json")
    new = read_json(EXPANSION / "data/lfrqa_retrieval.json")
    hashes = old["corpus_sha256"]
    require(old["collection"] == new["collection"] == "LoTTE technology/test"
            and hashes == new["corpus_sha256"]
            and old["max_whitespace_words"] == new["max_whitespace_words"] == 100,
            "B3 retrieval sources differ")

    documents = {}
    for name, expected_hash in hashes.items():
        path = TRANSFER / "data" / name
        require(file_hash(path) == expected_hash, f"Corpus hash mismatch: {path}")
        for batch in pq.ParquetFile(path).iter_batches(columns=["_id", "text"]):
            ids, texts = (column.to_pylist() for column in batch.columns)
            for pid, text in zip(ids, texts):
                pid = int(pid)
                if pid in pids:
                    require(pid not in documents, f"Duplicate source document: {pid}")
                    documents[pid] = (name, text)
    require(pids == documents.keys(), "Some R source documents were not found")
    frozen = []
    for case in cases:
        pid = case["pid"]
        shard, source_text = documents[pid]
        require(pid in reference[case["qid"]], f"Source ID is absent from gold: {case['qid']}")
        start = case["chunk"] * 100
        chunk = " ".join(source_text.split()[start:start + 100])
        require(all(quote in chunk for quote in case["quotes"]), f"R source quote mismatch: {pid}")
        frozen.append(dict(**case, shard=shard, source_id=f"lotte-tech-test-{pid}-{case['chunk']}",
                           replacement_text=chunk, replacement_text_sha256=text_hash(chunk)))
    result = dict(collection=old["collection"], corpus_sha256=hashes, cases=frozen)
    output = CONTROL_DATA / "r_swaps.json"
    if output.exists():
        require(read_json(output) == result, "Frozen R treatments differ from the original corpus")
        print("Verified frozen R treatments against the B3 corpora")
    else:
        atomic_json(output, result)
        print(f"Froze R treatments at {output}")


def archived_workflow(path, protocol, role, model, qid, question, seed):
    """Check archive identities and stages without opening a writable RunStore."""
    manifest = read_json(path / "manifest.json")
    output = read_json(path / "output.json")
    inputs = manifest["inputs"]
    condition = path.parent.name
    key = (model, qid, seed, condition)
    require((output["model"], output["task_id"], output["seed"], output["condition"]) == key
            and output["domain"] == inputs["domain"] == "LFRQA"
            and (inputs["model"], inputs["task"]["task_id"], inputs["seed"], inputs["condition"]) == key
            and inputs["task"] == {"task_id": qid, "question": question, "split": "test"},
            f"Archive key mismatch: {path}")
    store = RunStore(path, inputs)
    require(store.signature == manifest["signature"] and inputs["mode"] == "live",
            f"Archive manifest mismatch: {path}")
    stages = [store.cache(key) for key in output["stage_keys"]]
    roles = ["reviewer", "revision"] if role == "revision" else [role]
    previous = []
    require(len(stages) == len(roles), f"Archive stage count mismatch: {path}")
    for stage, expected_role in zip(stages, roles):
        require(stage and stage["stage"] == expected_role and stage["status"] == "success"
                and stage["finish_reason"] == "stop" and stage["parent_stage_keys"] == previous
                and stage["branch"] == condition and stage["task_id"] == qid and stage["seed"] == seed
                and stage["request"]["model"] == protocol["model"]["id"] and stage["mode"] == "live",
                f"Invalid stage or ancestor: {path}/{expected_role}")
        previous.append(stage["stage_key"])
    final = stages[-1]
    require(all(output[name] == final[name] for name in ("final_text", "text_sha256", "finish_reason"))
            and output["retrieved_ids"] == [p["id"] for p in inputs["passages"]]
            and output["archived_source_sha256"] == inputs["archived_source_sha256"],
            f"Archive output mismatch: {path}")
    return inputs, output, stages


def check_only_text_changes(control, treatment, previous, replacement, label):
    """Replace one literal substring and require full request equality."""
    trial = copy.deepcopy(control)
    original_user = trial["messages"][1]["content"]
    require(original_user.count(previous) == 1, f"Ambiguous intervention location: {label}")
    trial["messages"][1]["content"] = original_user.replace(previous, replacement, 1)
    require(trial == treatment, f"Changed request fields other than the intervention: {label}")


def archived_draft(archive, protocol, model, qid, question, seed):
    if archive == TRANSFER:
        path = D_ONLY / "responses" / f"LFRQA_{model}_{qid}_{seed}.json"
        saved = read_json(path)
        response = saved["response"]
        message = response["choices"][0]
        expected = build_payload(protocol, "writer", seed, build_messages(protocol, "writer", question, []))
        require(saved["payload"] == expected and message["finish_reason"] == "stop"
                and response["model"] == model and message["message"]["content"].strip(),
                f"Original D archive does not match the direct request: {path}")
        return message["message"]["content"], file_hash(path), relative(path)
    path = archive_path(archive, model, "D", qid, seed)
    inputs, output, (stage,) = archived_workflow(path, protocol, "writer", model, qid, question, seed)
    expected = build_payload(protocol, "writer", seed, build_messages(protocol, "writer", question, []))
    require(inputs["passages"] == [] and stage["request"] == expected, f"Invalid direct input: {path}")
    return output["final_text"], digest(output), relative(path / "output.json")


def m_pair(archive, protocol, tools, model, qid, question, seed):
    path = archive_path(archive, model, "M", qid, seed)
    inputs, output, (review, revision) = archived_workflow(path, protocol, "revision", model,
                                                          qid, question, seed)
    draft, draft_container_hash, draft_source = archived_draft(archive, protocol, model, qid,
                                                              question, seed)
    require(inputs["archived_draft"] == draft and inputs["archived_source_sha256"] == draft_container_hash,
            f"M draft provenance mismatch: {path}")
    evidence = inputs["passages"]
    expected_review = build_payload(protocol, "reviewer", seed, build_messages(
        protocol, "reviewer", question, evidence, draft=draft))
    require(expected_review == review["request"], f"Archived reviewer prompt mismatch: {path}")
    validation = tools.validate_review(review["final_text"], draft, review["finish_reason"])
    validation_path = path / "validations" / (review["stage_key"] + ".review.json")
    require(validation == output["validation"] and read_json(validation_path)
            == {"kind": "review", "result": validation, "run_signature": review["run_signature"],
                "stage_key": review["stage_key"]}, f"Archived review validation mismatch: {path}")

    def request(feedback):
        return build_payload(protocol, "revision", seed, build_messages(
            protocol, "revision", question, evidence, draft=draft, feedback=feedback))

    feedback = tools.revision_feedback(validation)
    empty = tools.revision_feedback({**validation, "accepted_issues": []})
    normal_payload, empty_payload = request(feedback), request(empty)
    require(normal_payload == revision["request"], f"Archived revision prompt mismatch: {path}")
    normal_issues = json.loads(feedback)["content_issues"]
    require({**json.loads(feedback), "content_issues": []} == json.loads(empty),
            f"Non-issue review data changed: {path}")
    check_only_text_changes(normal_payload, empty_payload, f"\n<review>\n{feedback}\n</review>",
                            f"\n<review>\n{empty}\n</review>", path)
    informative = bool(normal_issues)
    require((normal_payload != empty_payload) == informative, f"M input equality mismatch: {path}")
    return dict(kind="M", domain="LFRQA", qid=qid, model=model, seed=seed,
                cohort="original" if archive == TRANSFER else "added",
                accepted_issue_count=len(normal_issues), rejected_issue_count=len(validation["rejected_issues"]),
                review_parse_status=validation["parse_status"], informative=informative,
                draft_source=draft_source, draft_sha256=text_hash(draft),
                archived_output=relative(path / "output.json"),
                archive_review_stage=relative(path / "stages" / (review["stage_key"] + ".json")),
                archive_revision_stage=relative(path / "stages" / (revision["stage_key"] + ".json")),
                archived_revision_text_sha256=output["text_sha256"],
                draft_changed_in_archived_revision=output["text_sha256"] != text_hash(draft),
                review_validation=relative(validation_path),
                source_evidence_ids=[p["id"] for p in evidence],
                payloads={"feedback": normal_payload, "empty_feedback": empty_payload})


def r_pair(archive, protocol, model, qid, question, seed, passages, case):
    path = archive_path(archive, model, "R", qid, seed)
    inputs, output, (stage,) = archived_workflow(path, protocol, "writer", model, qid, question, seed)
    evidence = sanitized_passages(passages)
    require(inputs["passages"] == evidence and [p["rank"] for p in passages] == [1, 2, 3]
            and all(p["text_sha256"] == text_hash(p["text"]) for p in passages),
            f"Archive retrieval input mismatch: {path}")
    normal = build_payload(protocol, "writer", seed, build_messages(protocol, "writer", question, evidence))
    require(normal == stage["request"], f"Archived R writer prompt mismatch: {path}")
    index = case["rank"] - 1
    old = evidence[index]
    new = {**old, "text": case["replacement_text"]}
    local_evidence = evidence[:index] + [new] + evidence[index + 1:]
    alternate = build_payload(protocol, "writer", seed,
                              build_messages(protocol, "writer", question, local_evidence))
    require(case["source_id"] not in output["retrieved_ids"] and old["text"] != new["text"]
            and [p["id"] for p in local_evidence] == output["retrieved_ids"],
            f"Intervention must swap one source's text under its existing prompt ID: {path}")
    check_only_text_changes(normal, alternate, reference_block([old]), reference_block([new]), path)
    return dict(kind="R", domain="LFRQA", qid=qid, model=model, seed=seed,
                cohort="original" if archive == TRANSFER else "added",
                archived_output=relative(path / "output.json"),
                archived_writer_stage=relative(path / "stages" / (stage["stage_key"] + ".json")),
                archived_r_text_sha256=output["text_sha256"],
                rank=case["rank"], prompt_ids=output["retrieved_ids"],
                original_text_sha256=text_hash(old["text"]), original_words=len(old["text"].split()),
                alternate_source_id=case["source_id"], alternate_text_sha256=text_hash(new["text"]),
                alternate_words=len(new["text"].split()),
                expected_fact_zh=case["target_facts_zh"],
                payloads={"original": normal, "one_passage_swap": alternate})


def prepare(kind):
    design = read_json(EXPANSION / "data/design.json")
    require(file_hash(B3 / "source/protocol.json") == design["protocol_sha256"],
            "Frozen protocol hash mismatch")
    protocol = load_protocol()
    source_tools = review_tools(protocol)
    original = read_json(D_ONLY / "design.json")
    cohorts = [(TRANSFER, design["original_ids"]["LFRQA"], original["questions"]),
               (EXPANSION, design["new_ids"]["LFRQA"], design["questions"]["LFRQA"])]
    combined = {qid for _, ids, _ in cohorts for qid in ids}
    require(len(combined) == 40 and all(len(ids) == 20 for _, ids, _ in cohorts),
            "LFRQA analysis requires exactly 40 distinct questions")
    cases = {}
    if kind == "R":
        frozen = read_json(CONTROL_DATA / "r_swaps.json")
        definitions = read_json(CONTROL_DATA / "r_design.json")
        cases = {case["qid"]: case for case in frozen["cases"]}
        require(set(cases) == {d["qid"] for d in definitions} <= combined and all(
            all(cases[case["qid"]][key] == value for key, value in case.items())
            for case in definitions), "R control design and source snapshot mismatch")
        for case in cases.values():
            require(case["rank"] in (1, 2, 3)
                    and text_hash(case["replacement_text"]) == case["replacement_text_sha256"]
                    and all(quote in case["replacement_text"] for quote in case["quotes"]),
                    f"R replacement content changed: {case['qid']}")
    pairs = []
    for archive, ids, questions in cohorts:
        retrieval = read_json(archive / "data/lfrqa_retrieval.json")
        require(set(ids) == set(retrieval["passages"]), f"Wrong cohort: {archive}")
        if kind == "R":
            require(frozen["collection"] == retrieval["collection"]
                    and frozen["corpus_sha256"] == retrieval["corpus_sha256"],
                    f"R replacement must come from the same frozen domain: {archive}")
        for qid in ids:
            if kind == "R" and qid not in cases:
                continue
            for model in design["models"]:
                protocol["model"]["id"] = model
                for seed in design["seeds"]:
                    if kind == "M":
                        row = m_pair(archive, protocol, source_tools, model, qid, questions[qid], seed)
                    else:
                        row = r_pair(archive, protocol, model, qid, questions[qid], seed,
                                     retrieval["passages"][qid], cases[qid])
                    row["pair_id"] = "|".join(map(str, (qid, model, seed)))
                    row["payload_sha256"] = {name: digest(payload) for name, payload in row["payloads"].items()}
                    pairs.append(row)
    expected_count = (40 if kind == "M" else len(cases)) * len(design["models"]) * len(design["seeds"])
    require(len({pair["pair_id"] for pair in pairs}) == len(pairs) == expected_count,
            "Pair keys are incomplete or duplicated")
    return pairs


def verification_summary(kind, pairs):
    source = B3 / "source"
    common = dict(control=kind, questions=len({p["qid"] for p in pairs}), request_pairs=len(pairs),
                  queries_made=0, frozen_code_sha256={name: file_hash(source / name) for name in
                                                      ("protocol.json", "workflow.py", "review_tools.py")})
    if kind == "R":
        return dict(**common, next_stage_calls_fresh_both_arms=2 * len(pairs),
                    next_stage_calls_reusing_archived_original=len(pairs))
    informative = [row for row in pairs if row["informative"]]
    buckets = {}
    for row in pairs:
        key = f"{row['cohort']}/{row['model']}"
        bucket = buckets.setdefault(key, Counter())
        bucket["pairs"] += 1
        bucket["changed_input_pairs"] += row["informative"]
        bucket["identical_input_pairs"] += not row["informative"]
        bucket["revisions_changed_without_accepted_issues"] += (
            not row["informative"] and row["draft_changed_in_archived_revision"])
    return dict(**common, changed_input_pairs=len(informative),
                identical_input_pairs=len(pairs) - len(informative),
                accepted_issues=sum(row["accepted_issue_count"] for row in pairs),
                reviewer_parse_status=dict(Counter(row["review_parse_status"] for row in pairs)),
                by_cohort_and_model=buckets,
                next_stage_calls_fresh_both_arms=2 * len(informative),
                next_stage_calls_reusing_archived_feedback=len(informative),
                optional_calls_repeat_identical_requests=len(pairs) - len(informative))


def verify(kind):
    pairs = prepare(kind)
    summary = verification_summary(kind, pairs)
    summary["local_transport_smoke"] = verify_local_transport(kind, pairs)
    atomic_json(RESULTS / f"{kind.lower()}_requests.json", pairs)
    atomic_json(RESULTS / f"{kind.lower()}_verification.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def selected_arms(pair, mode):
    if pair["kind"] == "M" and not pair["informative"]:
        return []
    arms = list(pair["payloads"])
    return arms if mode == "fresh" else arms[1:]


def execute_pair(pair, protocol, transport, mode, out_root, *, continue_incomplete=False):
    """Execute one verified pair using B3 attempt journaling and its cache contract."""
    arms = selected_arms(pair, mode)
    if not arms:
        return []
    role = "revision" if pair["kind"] == "M" else "writer"
    task = {"task_id": pair["qid"], "split": "test"}
    run = out_root / pair["kind"] / mode / pair["model"] / f"{pair['qid']}_{pair['seed']}"
    protocol = copy.deepcopy(protocol)
    protocol["model"]["id"] = pair["model"]
    # Reverse order at the second seed when running matched contemporaneous arms.
    if pair["seed"] == 2718:
        arms.reverse()
    stages = []
    with RunStore(run, dict(mode="live", b31_control=pair["kind"], analysis_mode=mode,
                            pair_id=pair["pair_id"], payload_sha256=pair["payload_sha256"])) as store:
        # Bound both arms conservatively to one physical submission each.
        protocol["max_attempts_per_stage"] = 1
        client = StageClient(protocol, store, transport, max_api_attempts=len(arms),
                             max_total_output_tokens=len(arms) * protocol["stage_tokens"][role])
        for arm in arms:
            payload = pair["payloads"][arm]
            require(build_payload(protocol, role, pair["seed"], payload["messages"]) == payload,
                    f"Saved provider request does not match the current protocol: {pair['pair_id']}")
            stage = client.stage(task, pair["seed"], arm, role, payload["messages"], [])
            complete = stage["status"] == "success" and stage["finish_reason"] == "stop"
            require(complete or (continue_incomplete and not stage["fatal"]),
                    f"Generation needs reconciliation: {run}/{arm} ({stage['status']})")
            stages.append(stage)
    return stages


def verify_local_transport(kind, pairs):
    class FakeTransport:
        def __init__(self):
            self.sent = []

        def send(self, payload, context):
            self.sent.append((context["branch"], payload))
            return {"model": payload["model"],
                    "choices": [{"message": {"content": "Offline fixture."}, "finish_reason": "stop"}]}

    pair = next(p for p in pairs if p["seed"] == 2718 and p.get("informative", True))
    protocol, transport = load_protocol(), FakeTransport()
    RESULTS.mkdir(parents=True, exist_ok=True)
    workspace = TemporaryDirectory(prefix=".verify-", dir=RESULTS)
    out = Path(workspace.name).resolve()
    require(out.parent == RESULTS.resolve(), f"Verification output escaped its directory: {out}")
    with workspace:
        stages = execute_pair(pair, protocol, transport, "fresh", out)
        expected = [(arm, pair["payloads"][arm]) for arm in reversed(selected_arms(pair, "fresh"))]
        require(transport.sent == expected and len(stages) == len(expected), "Mock transport payload mismatch")
        resumed = execute_pair(pair, protocol, transport, "fresh", out)
        require(resumed == stages and transport.sent == expected, "Retry sent a cached provider request")
        if kind == "M":
            empty = next(p for p in pairs if not p["informative"])
            require(execute_pair(empty, protocol, transport, "fresh", out) == []
                    and transport.sent == expected, "An identical-input M pair started a request")
    return dict(pair_id=pair["pair_id"], mock_calls=len(expected), calls_added_on_resume=0)


def live_run(kind, mode, pair_ids, max_calls):
    from live_transport import HTTPTransport
    import os

    pairs = prepare(kind)
    if pair_ids:
        pairs = [pair for pair in pairs if pair["pair_id"] in pair_ids]
        require({p["pair_id"] for p in pairs} == set(pair_ids), "Unknown control pair ID")
    calls = sum(len(selected_arms(pair, mode)) for pair in pairs)
    require(calls > 0 and (max_calls is None or calls <= max_calls),
            f"Planned calls for this run: {calls}")
    protocol = load_protocol()
    transport = HTTPTransport(protocol["model"]["base_url"], os.environ[protocol["model"]["api_key_env"]])
    for pair in pairs:
        execute_pair(pair, protocol, transport, mode, RESULTS / "live")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("freeze-r", help="verify or recreate R treatment excerpts from the B3 shards")
    offline = subcommands.add_parser("verify", help="compare exact provider requests without network use")
    offline.add_argument("control", choices=("M", "R", "all"), default="all", nargs="?")
    live = subcommands.add_parser("run", help="submit a verified control to the model provider")
    live.add_argument("control", choices=("M", "R"))
    live.add_argument("--mode", choices=("fresh", "reuse"), required=True)
    live.add_argument("--pair", action="append", help="limit to this pair ID (repeatable)")
    live.add_argument("--max-calls", type=int, help="optional upper limit on physical submissions")
    args = parser.parse_args()
    if args.command == "freeze-r":
        freeze_r_sources()
    elif args.command == "verify":
        for kind in ("M", "R") if args.control == "all" else (args.control,):
            verify(kind)
    else:
        live_run(args.control, args.mode, args.pair, args.max_calls)


if __name__ == "__main__":
    main()
