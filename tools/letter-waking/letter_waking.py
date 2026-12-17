#!/usr/bin/env python3
"""Letter-decision waking metadata helper."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
ROOT = DATA / "letter-waking"
STATE = ROOT / "state.json"
LOG = ROOT / "log.jsonl"

def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"last_decision": None, "counts": {"draft": 0, "defer": 0, "quiet": 0}}

def decide(args):
    ROOT.mkdir(parents=True, exist_ok=True)
    state = load_state()
    state["last_decision"] = args.decision
    state["counts"][args.decision] = state["counts"].get(args.decision, 0) + 1
    STATE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    row = {"ts": datetime.now(timezone.utc).isoformat(), "decision": args.decision, "recipient_kind": args.recipient_kind}
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    print(json.dumps(state))

def validate(args):
    state = load_state()
    assert set(state["counts"]) <= {"draft", "defer", "quiet"}
    print("OK")

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("decide")
    d.add_argument("decision", choices=["draft", "defer", "quiet"])
    d.add_argument("--recipient-kind", default="unknown")
    d.set_defaults(func=decide)
    v = sub.add_parser("validate")
    v.set_defaults(func=validate)
    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()
