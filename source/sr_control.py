"""Verify frozen LFRQA SR−R inputs and exercise the v31 planning gate offline."""
import argparse
from collections import Counter
from itertools import product
import json
import math

from controls import (B3, D_ONLY, EXPANSION, RESULTS, ROOT, TRANSFER, archived_workflow,
                      archive_path, atomic_json, build_messages, build_payload,
                      check_only_text_changes, digest, file_hash, load_protocol,
                      read_json, reference_block, relative, require, sanitized_passages, text_hash)
from archive import DETECTORS, index
from plan_gate import writer_request


OUTPUT = RESULTS / "sr"
AUDIT = ROOT / "results/audit/question_audit.json"
PREWRITING = "\n<prewriting_material>\n{}\n</prewriting_material>"
FIXTURE_TEXT = (
    "This synthetic entry checks that the Writer request preserves the archived question and "
    "the exact ordered evidence when an otherwise valid plan is inserted. Its language "
    "deliberately makes no statement about the answer. It is created by the offline verifier, "
    "carries no model response, and must never be used as the treatment text for a live submission."
)


def frozen_writer_pair(protocol, question, passages, seed, archived_r_request, planner):
    """Build SR from a Planner result while proving the archived R settings are preserved."""
    evidence = sanitized_passages(passages)
    control = writer_request(protocol, question, evidence, seed)["payload"]
    require(control == archived_r_request, "Current R prompt/settings differ from the frozen request")
    gated = writer_request(protocol, question, evidence, seed, planner)
    disposition = gated["disposition"]
    if disposition == "plan_used":
        require(gated["validation"]["forward_raw"] and gated["payload"] != control,
                "A valid plan must enter a different Writer input")
        check_only_text_changes(
            control, gated["payload"], PREWRITING.format("(none)"),
            PREWRITING.format(planner["final_text"]), question,
        )
    elif disposition == "invalid_plan_fallback":
        require(not gated["validation"]["forward_raw"] and gated["payload"] == control,
                "An invalid plan must give the exact no-plan Writer input")
    else:
        require(disposition == "planner_failed" and gated["payload"] is None,
                "A failed Planner must block the SR Writer")
    return gated


def exercise_gate(protocol, question, passages, seed, r_request):
    sample = dict(target="Synthetic offline fixture", requested_attribute="Verify input equality",
                  answer_points=[dict(point=FIXTURE_TEXT, source=[passages[0]["id"]])], unresolved=[])
    good = dict(status="success", finish_reason="stop", final_text=json.dumps(sample, ensure_ascii=False))
    tested = frozen_writer_pair(protocol, question, passages, seed, r_request, good)
    require(tested["disposition"] == "plan_used" and tested["validation"]["within_target_words"],
            "The valid synthetic fixture did not exercise forwarding")
    unknown = json.dumps({**sample, "answer_points": [{**sample["answer_points"][0],
                                                       "source": ["synthetic_unknown_passage_id"]}]})
    fixtures = {
        "invalid_json": {**good, "final_text": "{"},
        "unknown_source_id": {**good, "final_text": unknown},
        "incomplete_response": {**good, "finish_reason": "length"},
    }
    for error, fixture in fixtures.items():
        result = frozen_writer_pair(protocol, question, passages, seed, r_request, fixture)
        require(result["disposition"] == "invalid_plan_fallback"
                and result["validation"]["errors"] == [error], f"Wrong gate result: {error}")
    failure = frozen_writer_pair(protocol, question, passages, seed, r_request, {"status": "network_error"})
    require(failure["disposition"] == "planner_failed", "Failed Planner was forwarded")
    return dict(synthetic_only=True, plan_text=good["final_text"], validation=tested["validation"],
                writer_request=tested["payload"], writer_request_sha256=digest(tested["payload"]))


def score_bundles(archive, expected, files, config_sha, backend_sha):
    bundles = {}
    for detector in DETECTORS:
        path = archive / "results/scores" / f"{detector}.json"
        files.add(path)
        bundle = read_json(path)
        require(bundle["detector"] == detector and bundle["config_sha256"] == config_sha
                and bundle["scorer_sha256"] == backend_sha, f"Scorer provenance mismatch: {path}")
        rows = index((r for r in bundle["rows"] if r["domain"] == "LFRQA" and r["condition"] == "R"),
                     lambda r: (r["task_id"], r["model"], r["seed"]))
        require(set(rows) == expected, f"Unexpected archived R score keys: {path}")
        bundles[detector] = (path, rows)
    return bundles


def verify_scores(bundles, key, audited_answer, archived_sha):
    require(audited_answer["text_sha256"] == archived_sha, f"Audit R answer hash mismatch: {key}")
    primary_sha = audited_answer["primary_sha256"]
    for detector, (path, mapping) in bundles.items():
        row = mapping[key]
        require(row["text_sha256"] == archived_sha and row["primary_sha256"] == primary_sha
                and text_hash(row["primary_text"]) == primary_sha
                and row["full_gpt2_tokens"] == audited_answer["primary_tokens"]
                and row["score"] == audited_answer["scores"][detector] and math.isfinite(row["score"]),
                f"R score/view provenance mismatch: {path}, {key}")
    return dict(primary_sha256=primary_sha,
                by_detector={d: dict(path=relative(p), raw_score=rows[key]["score"])
                             for d, (p, rows) in bundles.items()})


def collect():
    protocol_path = B3 / "source/protocol.json"
    workflow_path = B3 / "source/workflow.py"
    design_path = EXPANSION / "data/design.json"
    origin_path = D_ONLY / "design.json"
    compare_path = EXPANSION / "results/comparison.json"
    config_path = B3 / "config.json"
    backend_path = B3 / "source/native_backends.py"
    review_path = B3 / "source/review_tools.py"
    files = {protocol_path, workflow_path, design_path, origin_path, compare_path,
             config_path, backend_path, review_path}
    hashes = {path: file_hash(path) for path in files}
    design, original = read_json(design_path), read_json(origin_path)
    config, comparison = read_json(config_path), read_json(compare_path)
    require(hashes[protocol_path] == design["protocol_sha256"] == original["protocol_sha256"]
            and digest(design) == comparison["design_sha256"], "Frozen B3 protocol/design hash mismatch")
    require(config["analysis"]["primary_view"] == "primary"
            and config["detection"]["primary_max_gpt2_tokens"] == 128
            and config["detection"]["minimum_gpt2_tokens"] == 16
            and set(comparison["results"]) == set(DETECTORS), "Unexpected frozen detector specification")
    models, seeds = design["models"], design["seeds"]
    old, new = design["original_ids"]["LFRQA"], design["new_ids"]["LFRQA"]
    qids = old + new
    require(old == original["domain_ids"]["LFRQA"] and original["models"] == models
            and original["seeds"] == seeds and len(old) == len(new) == 20 and len(set(qids)) == 40
            and seeds == [1729, 2718] and len(set(models)) == 2, "Unexpected LFRQA roster")
    audits = index(read_json(AUDIT), lambda row: row["qid"])
    require(set(audits) == set(qids), "v31 audit has a different question roster")
    cohorts = ((TRANSFER, old, original["questions"]), (EXPANSION, new, design["questions"]["LFRQA"]))
    protocol = load_protocol()
    pairs = []
    number = 0
    for dataset, cohort_ids, questions in cohorts:
        retrieval_path = dataset / "data/lfrqa_retrieval.json"
        files.add(retrieval_path)
        retrieval = read_json(retrieval_path)
        expected = set(product(cohort_ids, models, seeds))
        score_rows = score_bundles(dataset, expected, files, hashes[config_path], hashes[backend_path])
        require(set(retrieval["passages"]) == set(cohort_ids)
                and retrieval["questions_sha256"] == digest({qid: questions[qid] for qid in cohort_ids}),
                f"Frozen retrieval question roster mismatch: {retrieval_path}")
        for qid in cohort_ids:
            number += 1
            question = questions[qid]
            audit = audits[qid]
            passages = retrieval["passages"][qid]
            require(audit["number"] == f"{number:02}" and audit["question"] == question
                    and audit["passages"] == passages
                    and [p["rank"] for p in passages] == [1, 2, 3]
                    and all(p["text_sha256"] == text_hash(p["text"])
                            and p["id"] == f"lotte-tech-test-{p['pid']}-{p['chunk']}" for p in passages),
                    f"Frozen question/top-3 mismatch: {qid}")
            evidence = sanitized_passages(passages)
            reference = reference_block(evidence)
            context = f"Question: {question}\n<reference_passages>\n{reference}\n</reference_passages>"
            answers = index((r for r in audit["answers"] if r["condition"] == "R"),
                            lambda r: (qid, r["model"], r["seed"]))
            require(set(answers) == set(product((qid,), models, seeds)), f"Archive audit R key mismatch: {qid}")
            for model, seed in product(models, seeds):
                key = qid, model, seed
                protocol["model"]["id"] = model
                archive = archive_path(dataset, model, "R", qid, seed)
                manifest, output, (stage,) = archived_workflow(archive, protocol, "writer", model, qid, question, seed)
                control = stage["request"]
                stage_path = archive / "stages" / f"{stage['stage_key']}.json"
                require(manifest["passages"] == evidence and manifest["protocol_sha256"] == hashes[protocol_path]
                        and manifest["workflow_sha256"] == hashes[workflow_path]
                        and manifest["review_tools_sha256"] == hashes[review_path]
                        and output["retrieved_ids"] == [p["id"] for p in evidence] == answers[key]["retrieved_ids"]
                        and answers[key]["path"].partition("/")[2] == relative(archive / "output.json")
                        and stage["request_sha256"] == digest(control), f"R request/provenance mismatch: {archive}")
                planner = build_payload(protocol, "planner", seed,
                                        build_messages(protocol, "planner", question, evidence))
                require(all(request["messages"][1]["content"].startswith(context + "\n")
                            for request in (control, planner))
                        and all(planner[k] == control[k] for k in ("model", "seed", "stream", *protocol["sampling"])),
                        f"Planner must use the same question, evidence, generator and seed as R: {key}")
                case = exercise_gate(protocol, question, evidence, seed, control)
                score_link = verify_scores(score_rows, key, answers[key], output["text_sha256"])
                pairs.append(dict(
                    number=f"{number:02}", qid=qid, model=model, seed=seed,
                    key="|".join(map(str, key)), cohort="original" if dataset == TRANSFER else "added",
                    question_sha256=text_hash(question), retrieved_ids=output["retrieved_ids"],
                    evidence_text_sha256=[p["text_sha256"] for p in passages],
                    reference_block_sha256=text_hash(reference),
                    retrieval_archive=relative(retrieval_path),
                    r_archive=dict(manifest=relative(archive / "manifest.json"), output=relative(archive / "output.json"),
                                   stage=relative(stage_path), stage_key=stage["stage_key"],
                                   stage_file_sha256=file_hash(stage_path), text_sha256=output["text_sha256"],
                                   **score_link),
                    r_writer_request=control, r_writer_request_sha256=stage["request_sha256"],
                    sr_planner_request=planner, sr_planner_request_sha256=digest(planner),
                    sr_writer_fixture=case,
                ))
    require(len({row["key"] for row in pairs}) == len(pairs) == 160, "Duplicate or missing SR−R pair")
    n = len(pairs)
    budgets = {
        "reuse_archived_R": dict(planner=n, sr_writer=n, r_writer=0, total=2*n),
        "fresh_both_arms": dict(planner=n, sr_writer=n, r_writer=n, total=3*n),
    }
    verification = dict(
        domain="LFRQA", questions=len(qids), models=models, seeds=seeds, pairs=n,
        by_cohort=dict(Counter(row["cohort"] for row in pairs)), top_3_bindings=n,
        passage_slot_bindings=3*n, exact_archived_r_requests=n, exact_plan_only_writer_pairs=n,
        matching_planner_question_reference_and_sampling=n,
        verified_r_score_rows=n*len(DETECTORS), exact_primary_view_hashes=n,
        fallback_to_exact_r_by_fixture={kind: n for kind in ("invalid_json", "unknown_source_id", "incomplete_response")},
        sr_writer_blocked_on_synthetic_planner_failure=n, api_submissions=0,
        provider_generated_sr_requests=0, budgets=budgets,
        budgets_exclude="Provider retries; the nominal counts assume one completed Planner and planned writer per block",
        detectors=list(DETECTORS), primary_view="primary", primary_max_gpt2_tokens=128,
        minimum_gpt2_tokens=16,
        writer_options={k: v for k, v in pairs[0]["r_writer_request"].items() if k not in ("model", "seed", "messages")},
        planner_max_tokens=protocol["stage_tokens"]["planner"],
        b3_file_sha256={relative(path): hashes[path] if path in hashes else file_hash(path) for path in sorted(files)},
        b31_file_sha256={p.relative_to(ROOT).as_posix(): file_hash(p)
                         for p in (AUDIT, ROOT / "source/plan_gate.py")},
        request_bundle_sha256=digest(pairs),
    )
    return pairs, verification


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", required=True, help="Verify and write offline request artifacts")
    parser.parse_args()
    pairs, verification = collect()
    atomic_json(OUTPUT / "requests.json", pairs)
    atomic_json(OUTPUT / "verification.json", verification)
    print(f"Verified {len(pairs)} paired request scaffolds, "
          f"{verification['verified_r_score_rows']} archived scores and all gate fixtures. "
          "No API submissions.")


if __name__ == "__main__":
    main()
