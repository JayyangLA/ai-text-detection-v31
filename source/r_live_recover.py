"""Recover one interrupted B31 R pair in a separate journal under a cumulative cap."""
import argparse
import os

from controls import RESULTS, execute_pair, load_protocol, prepare, read_jsonl, require


CANONICAL = RESULTS / "live/R/fresh"
RECOVERY_ROOT = RESULTS / "recovery/live"


def attempts(root, pair):
    path = root / pair["model"] / f"{pair['qid']}_{pair['seed']}" / "attempts.jsonl"
    return read_jsonl(path) if path.is_file() else []


def inspect():
    """Require 15 complete original journals and one prefix ending in a failed request."""
    pairs = prepare("R")
    require(len(pairs) == 16, "Expected all 16 frozen pairs")
    missing = []
    submitted = 0
    for pair in pairs:
        records = attempts(CANONICAL, pair)
        started = records[::2]
        finished = records[1::2]
        submitted += len(started)
        arms = tuple(pair["payloads"])
        if pair["seed"] == 2718:
            arms = arms[::-1]
        require(0 < len(started) <= 2 and len(started) == len(finished)
                and [r["event"] for r in records] == ["attempt_started", "attempt_finished"] * len(started),
                f"Canonical journal is incomplete or has unexpected attempts: {pair['pair_id']}")
        for arm, start, end in zip(arms[:len(started)], started, finished, strict=True):
            require(start["branch"] == arm and start["request"] == pair["payloads"][arm]
                    and start["attempt_id"] == end["attempt_id"], pair["pair_id"])
        if len(finished) == 2:
            require(all(r["status"] == "success" for r in finished), pair["pair_id"])
        else:
            require(finished[0]["status"] == "network_error"
                    and finished[0]["billing_uncertain"] and not finished[0].get("response"),
                    f"Expected a single writer network failure: {pair['pair_id']}")
            missing.append(pair)
    require(len(missing) == 1 and submitted == 31, "Expected exactly one missing pair and 31 original submissions")
    selected = missing[0]
    recovery_directory = RECOVERY_ROOT / "R/fresh"
    logs = list(recovery_directory.glob("*/*/attempts.jsonl"))
    expected_log = (recovery_directory / selected["model"] / f"{selected['qid']}_{selected['seed']}"
                    / "attempts.jsonl")
    require(all(p == expected_log for p in logs), "Recovery journal includes an unrelated pair")
    recovered = attempts(recovery_directory, selected)
    n = sum(r["event"] == "attempt_started" for r in recovered)
    require(n <= 2, "Recovery already exceeded its per-pair cap")
    return selected, submitted, n


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Inspect existing journals without contacting the provider")
    parser.add_argument("--max-total-submissions", type=int,
                        help="Explicitly authorized cumulative cap, including the original failed submission")
    args = parser.parse_args()
    pair, submitted, recovered = inspect()
    print(f"Canonical submissions: {submitted}; recovery submissions: {recovered}; "
          f"recovery pair: {pair['pair_id']}; cumulative ceiling: {submitted + 2}", flush=True)
    if args.verify:
        return
    require(args.max_total_submissions == submitted + 2, "The recovery requires a cumulative cap of 33")
    protocol = load_protocol()
    from live_transport import HTTPTransport

    transport = HTTPTransport(protocol["model"]["base_url"], os.environ[protocol["model"]["api_key_env"]])
    execute_pair(pair, protocol, transport, "fresh", RECOVERY_ROOT)


if __name__ == "__main__":
    main()
