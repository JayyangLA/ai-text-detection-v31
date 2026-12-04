"""Run the frozen 160 LFRQA planning pairs with a 480-submission ceiling."""
import argparse
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import copy
from itertools import islice
import os
import threading
import time
from uuid import uuid4

from controls import (B3, RunStore, StageClient, atomic_json, build_payload, digest,
                      load_protocol, read_json, require, sanitized_passages)
from sr_control import AUDIT, OUTPUT, collect, frozen_writer_pair
from workflow import append_event, now


LIVE_ROOT = OUTPUT / "live/fresh"
BATCH_LOG = OUTPUT / "live/batches.jsonl"
NOMINAL_CALLS = 480


def frozen_batch():
    pairs, verified = collect()
    require(pairs == read_json(OUTPUT / "requests.json") and verified == read_json(OUTPUT / "verification.json"),
            "The archived R baseline or frozen SR design changed")
    require(len(pairs) == 160 and verified["budgets"]["fresh_both_arms"]["total"] == NOMINAL_CALLS,
            "Unexpected number of authorized pairs")
    audit = {q["qid"]: q for q in read_json(AUDIT)}
    retrievals = {}
    for pair in pairs:
        path = pair["retrieval_archive"]
        if path not in retrievals:
            retrievals[path] = read_json(B3 / path)["passages"]
        yield pair, audit[pair["qid"]]["question"], sanitized_passages(retrievals[path][pair["qid"]])


def run_path(root, pair):
    return root / pair["model"] / f"{pair['qid']}_{pair['seed']}"


def manifest_input(pair):
    return dict(mode="live", b31_control="SR", analysis_mode="fresh", pair_id=pair["key"],
                r_writer_request_sha256=pair["r_writer_request_sha256"],
                sr_planner_request_sha256=pair["sr_planner_request_sha256"])


def writers_in_order(seed):
    return ("R", "SR") if seed == 1729 else ("SR", "R")


class PacedTransport:
    """Share one request-start pace across concurrent, independent pairs."""

    def __init__(self, transport, seconds=0.75):
        self.transport = transport
        self.seconds = seconds
        self.lock = threading.Lock()
        self.next_start = 0.0

    def send(self, payload, context):
        with self.lock:
            time.sleep(max(0.0, self.next_start - time.monotonic()))
            self.next_start = time.monotonic() + self.seconds
        return self.transport.send(payload, context)


def execute_block(block, protocol, transport, root=LIVE_ROOT):
    pair, question, evidence = block
    protocol = copy.deepcopy(protocol)
    protocol["model"]["id"] = pair["model"]
    protocol["max_attempts_per_stage"] = 1
    task = dict(task_id=pair["qid"], split="test", question=question)
    seed = pair["seed"]
    path = run_path(root, pair)
    with RunStore(path, manifest_input(pair)) as store:
        cap = protocol["stage_tokens"]["planner"] + 2 * protocol["stage_tokens"]["writer"]
        client = StageClient(protocol, store, transport, max_api_attempts=3, max_total_output_tokens=cap)
        plan_payload = pair["sr_planner_request"]
        require(build_payload(protocol, "planner", seed, plan_payload["messages"]) == plan_payload,
                f"Planner request differs from the frozen design: {pair['key']}")
        planner = client.stage(task, seed, "SR", "planner", plan_payload["messages"], [])
        gated = frozen_writer_pair(protocol, question, evidence, seed, pair["r_writer_request"], planner)
        if gated["validation"] is not None:
            store.validation(planner, "plan", gated["validation"])
        stages = {"planner": planner}
        for arm in writers_in_order(seed):
            if arm == "R":
                messages = pair["r_writer_request"]["messages"]
                require(build_payload(protocol, "writer", seed, messages) == pair["r_writer_request"],
                        f"R Writer request differs from the archive: {pair['key']}")
                stages[arm] = client.stage(task, seed, arm, "writer", messages, [])
            else:
                payload = gated["payload"]
                stages[arm] = client.stage(task, seed, arm, "writer",
                                           payload["messages"] if payload is not None else None, [planner],
                                           blocked_reason="planner_failed" if payload is None else None)
        result = dict(pair_id=pair["key"], qid=pair["qid"], model=pair["model"], seed=seed,
                      retrieved_ids=pair["retrieved_ids"], disposition=gated["disposition"],
                      validation=gated["validation"],
                      stage_keys={name: row["stage_key"] for name, row in stages.items()},
                      stage_status={name: row["status"] for name, row in stages.items()},
                      physical_submissions=client.physical_attempts)
        result_path = path / "output.json"
        if result_path.exists():
            require(read_json(result_path) == result, f"Previously saved pair output changed: {path}")
        else:
            atomic_json(result_path, result)
    return result, any(row["fatal"] for row in stages.values())


def run_batch(blocks, protocol, transport, workers):
    queue = iter(blocks)
    summary = Counter()
    outcomes = Counter()
    submitted = 0
    fatal = False
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {pool.submit(execute_block, block, protocol, transport) for block in islice(queue, workers)}
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                result, failed = future.result()
                fatal |= failed
                submitted += result["physical_submissions"]
                require(submitted <= NOMINAL_CALLS, "Submission cap exceeded")
                summary[result["disposition"]] += 1
                outcomes.update(f"{k}:{v}" for k, v in result["stage_status"].items() if v != "success")
            if not fatal:
                for _ in done:
                    block = next(queue, None)
                    if block is not None:
                        pending.add(pool.submit(execute_block, block, protocol, transport))
            count = sum(summary.values())
            if count == len(blocks) or count % 20 < len(done):
                print(f"{count}/{len(blocks)} pairs; {submitted} submissions; "
                      f"gate {dict(summary)}; stage exceptions {dict(outcomes)}", flush=True)
    require(not fatal, "Provider or protocol failure stopped new pair submissions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true", help="Verify frozen inputs without provider calls")
    mode.add_argument("--max-calls", type=int, choices=(NOMINAL_CALLS,), help="Opt in to the frozen live batch")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    args = parser.parse_args()
    blocks = list(frozen_batch())
    if args.verify:
        print(f"Verified {len(blocks)} pairs and a maximum of {NOMINAL_CALLS} planned submissions")
        return

    from live_transport import HTTPTransport

    protocol = load_protocol()
    provider = HTTPTransport(protocol["model"]["base_url"], os.environ[protocol["model"]["api_key_env"]],
                             interval=0.0)
    BATCH_LOG.parent.mkdir(parents=True, exist_ok=True)
    invocation = dict(invocation_id=uuid4().hex, workers=args.workers, nominal_call_cap=NOMINAL_CALLS)
    append_event(BATCH_LOG, dict(**invocation, event="started", timestamp_utc=now()))
    try:
        run_batch(blocks, protocol, PacedTransport(provider), args.workers)
    except BaseException:
        append_event(BATCH_LOG, dict(**invocation, event="interrupted", timestamp_utc=now()))
        raise
    append_event(BATCH_LOG, dict(**invocation, event="finished", timestamp_utc=now()))


if __name__ == "__main__":
    main()
