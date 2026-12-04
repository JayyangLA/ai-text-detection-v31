"""Submit at most one attempt for each of the 138 frozen M revision requests."""
import argparse
from collections import Counter
import os
import time

from controls import (RESULTS, RunStore, execute_pair, load_protocol, prepare, read_json,
                      read_jsonl, require)


CANONICAL = RESULTS / "live"
RECOVERY = RESULTS / "recovery/live"
FOLLOWUP = RESULTS / "recovery_2/live"


def frozen_pairs():
    pairs = prepare("M")
    require(pairs == read_json(RESULTS / "m_requests.json"), "Frozen M request snapshot differs")
    informative = [p for p in pairs if p["informative"]]
    require(len(pairs) == 160 and len(informative) == 69
            and len({p["qid"] for p in informative}) == 34
            and all(tuple(p["payloads"]) == ("feedback", "empty_feedback") for p in informative),
            "Unexpected M study roster")
    return informative


def pair_directory(root, pair):
    return root / "M/fresh" / pair["model"] / f"{pair['qid']}_{pair['seed']}"


def failed_requests(root, pairs):
    """Select only authorized branches with a terminal journal and no usable answer."""
    expected = {pair_directory(root, pair) for pair in pairs}
    actual = {p.parent for p in (root / "M/fresh").glob("*/*/manifest.json")}
    require(actual == expected, "Finish the preceding batch before selecting failed requests")
    recovery = []
    for pair in pairs:
        directory = pair_directory(root, pair)
        arms = tuple(pair["payloads"])
        if pair["seed"] == 2718:
            arms = arms[::-1]
        journal = read_jsonl(directory / "attempts.jsonl")
        require([entry["event"] for entry in journal] == ["attempt_started", "attempt_finished"] * len(arms),
                f"Pair does not have exactly the expected terminal attempts: {pair['pair_id']}")
        manifest = dict(mode="live", b31_control="M", analysis_mode="fresh", pair_id=pair["pair_id"],
                        payload_sha256=pair["payload_sha256"])
        store = RunStore(directory, manifest)
        require(read_json(directory / "manifest.json") == dict(signature=store.signature, inputs=manifest), directory)
        failed = {}
        for arm, start, end in zip(arms, journal[::2], journal[1::2], strict=True):
            payload = pair["payloads"][arm]
            stage = store.cache(start["stage_key"])
            require(stage and start["branch"] == arm and start["request"] == payload
                    and stage["request"] == payload and stage["branch"] == arm
                    and stage["physical_attempts"] == 1 and end["attempt_id"] == start["attempt_id"]
                    and end["stage_key"] == start["stage_key"] and end["status"] == stage["status"],
                    f"Cannot reconcile journal: {pair['pair_id']}/{arm}")
            if stage["status"] != "success" or stage["finish_reason"] != "stop":
                require(not stage["fatal"], f"Fatal provider error requires review: {pair['pair_id']}/{arm}")
                failed[arm] = payload
        if failed:
            recovery.append({**pair, "payloads": {arm: pair["payloads"][arm] for arm in pair["payloads"] if arm in failed}})
    return recovery


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true", help="Inspect the frozen requests without submitting")
    mode.add_argument("--max-calls", type=int, choices=(138,), help="Opt in to the 138-request fresh batch")
    mode.add_argument("--verify-recovery", action="store_true", help="Count missing answers after the original batch")
    mode.add_argument("--recover-max-total-calls", type=int, help="Submit only failed original arms under a confirmed total cap")
    parser.add_argument("--recovery-round", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    pairs = frozen_pairs()
    if args.verify:
        print("Verified 69 informative pairs across 34 questions and 138 frozen revision requests.")
        return

    output = CANONICAL
    if args.verify_recovery or args.recover_max_total_calls is not None:
        pairs = failed_requests(CANONICAL, pairs)
        spent = 138
        output = RECOVERY
        if args.recovery_round == 2:
            spent += sum(len(pair["payloads"]) for pair in pairs)
            pairs = failed_requests(RECOVERY, pairs)
            output = FOLLOWUP
        retries = sum(len(pair["payloads"]) for pair in pairs)
        ceiling = spent + retries
        current = {p.parent for p in (output / "M/fresh").glob("*/*/manifest.json")}
        require(current <= {pair_directory(output, pair) for pair in pairs},
                "Recovery archive includes a pair that needed no repeat")
        print(f"Prior submissions: {spent}; recoverable arms: {retries}; required total cap: {ceiling}", flush=True)
        if args.verify_recovery or retries == 0:
            return
        require(args.recover_max_total_calls >= ceiling, f"Recovery requires an explicit total cap of at least {ceiling}")

    from live_transport import HTTPTransport

    protocol = load_protocol()
    transport = HTTPTransport(protocol["model"]["base_url"], os.environ[protocol["model"]["api_key_env"]])
    outcomes = Counter()
    for position, pair in enumerate(pairs, 1):
        stages = execute_pair(pair, protocol, transport, "fresh", output, continue_incomplete=True)
        for stage in stages:
            if stage["status"] == "success" and stage["finish_reason"] == "stop":
                outcomes["success"] += 1
            else:
                reason = stage["status"] if stage["status"] != "success" else stage["finish_reason"]
                outcomes[reason] += 1
                print(f"{pair['pair_id']} {stage['branch']}: {reason}", flush=True)
                if reason == "http_429":
                    time.sleep(10)
        if position % 10 == 0 or position == len(pairs):
            print(f"{position}/{len(pairs)} pairs visited; terminal results {dict(outcomes)}", flush=True)


if __name__ == "__main__":
    main()
