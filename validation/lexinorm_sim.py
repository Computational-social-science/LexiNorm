"""Prepare development-only memory for the proposer and selector of a spelling policy."""

import argparse
import hashlib
import json
from pathlib import Path

ARMS = ("ordinary", "diagnoses", "full")
SEED = Path(__file__).with_name("lexinorm-sim-development.json")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write_new(path, record):
    data = (json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    with path.open("xb") as stream:
        stream.write(data)


def filled(record, fields):
    return all(isinstance(record.get(k), str) and record[k].strip() for k in fields)


def packet(history, arm):
    if history["schema"] != 1 or history["scope"] != "development" or arm not in ARMS:
        raise ValueError("Expected a development-only history and a known arm")
    entries = history["entries"]
    problems = [entry["problem"] for entry in entries]
    if len(set(problems)) != len(problems):
        raise ValueError("Duplicate problem in history")
    if arm == "full":
        return entries
    if arm == "diagnoses":
        return [{"problem": problem} for problem in problems]
    return []


def prepare(history_bytes, arm, proposal):
    required = ("round", "problem", "change", "rationale", "prediction", "context")
    if set(proposal) != set(required) or not filled(proposal, required):
        raise ValueError("Incomplete pre-evaluation proposal")
    view = packet(json.loads(history_bytes), arm)
    seen = json.dumps(view, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return {
        "schema": 1,
        "history_sha256": digest(history_bytes),
        "packet_sha256": digest(seen),
        "arm": arm,
        "proposal": proposal,
    }


def continue_history(history_bytes, plan, outcome):
    if prepare(history_bytes, plan["arm"], plan["proposal"]) != plan:
        raise ValueError("Plan does not bind the supplied history and arm")
    fields = ("plan_sha256", "decision", "observed", "evidence", "feedback_scope")
    if set(outcome) != set(fields) or not filled(outcome, fields):
        raise ValueError("Incomplete selection record")
    if outcome["feedback_scope"] != "development":
        raise ValueError("Only development feedback may enter memory")
    if outcome["decision"] not in ("adopt", "retain-incumbent"):
        raise ValueError("Unknown selection")
    history = json.loads(history_bytes)
    proposal = plan["proposal"]
    if any(
        a.get("round") == proposal["round"]
        for entry in history["entries"]
        for a in entry["attempts"]
    ):
        raise ValueError("Round already appears in history")
    if outcome["decision"] == "adopt":
        entry = next(
            (e for e in history["entries"] if e["problem"] == proposal["problem"]), None
        )
        if entry is None:
            entry = {"problem": proposal["problem"], "attempts": []}
            history["entries"].append(entry)
        entry["attempts"].append(
            {
                **{k: v for k, v in proposal.items() if k != "problem"},
                "origin": "selected-development-edit",
                "observed": outcome["observed"],
                "evidence": outcome["evidence"],
            }
        )
    return history


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("view", "plan", "select"):
        cmd = commands.add_parser(command)
        cmd.add_argument("--history", type=Path, default=SEED)
        if command in ("view", "plan"):
            cmd.add_argument("--arm", choices=ARMS, required=True)
        if command == "plan":
            cmd.add_argument("--proposal", type=Path, required=True)
        if command == "select":
            cmd.add_argument("--plan", type=Path, required=True)
            cmd.add_argument("--outcome", type=Path, required=True)
        if command != "view":
            cmd.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = args.history.read_bytes()
        if args.command == "view":
            print(json.dumps(packet(json.loads(raw), args.arm), ensure_ascii=True))
        elif args.command == "plan":
            write_new(args.output, prepare(raw, args.arm, read(args.proposal)))
        else:
            plan_bytes = args.plan.read_bytes()
            outcome = read(args.outcome)
            if outcome.get("plan_sha256") != digest(plan_bytes):
                raise ValueError("Outcome names a different pre-evaluation plan")
            write_new(
                args.output, continue_history(raw, json.loads(plan_bytes), outcome)
            )
    except (OSError, TypeError, ValueError, KeyError) as error:
        parser.exit(2, f"Memory operation failed: {error}\n")


if __name__ == "__main__":
    main()
