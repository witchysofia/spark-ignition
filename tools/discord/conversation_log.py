#!/usr/bin/env python3
"""Metadata/summary conversation log for a Discord doorway.

Rows must not contain private message bodies or confidences.
"""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
LOG = DATA / "discord" / "conversation-log.jsonl"

def append(args):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "channel_id": args.channel_id,
        "is_dm": args.is_dm,
        "reason": args.reason,
        "summary": args.summary,
        "spoke": args.spoke,
        "reacted": args.reacted,
        "sent": args.sent,
        "wake_ids": args.wake_ids,
        "message_ids": args.message_ids,
    }
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("appended")

def recent(args):
    if not LOG.exists():
        print("[]")
        return
    rows = [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines() if line.strip()]
    print(json.dumps(rows[-args.limit:], ensure_ascii=False, indent=2))

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("append")
    a.add_argument("--channel-id", required=True)
    a.add_argument("--is-dm", action="store_true")
    a.add_argument("--reason", required=True)
    a.add_argument("--summary", required=True)
    a.add_argument("--spoke", action="store_true")
    a.add_argument("--reacted", action="store_true")
    a.add_argument("--sent", type=int, default=0)
    a.add_argument("--wake-ids", nargs="*", default=[])
    a.add_argument("--message-ids", nargs="*", default=[])
    a.set_defaults(func=append)
    r = sub.add_parser("recent")
    r.add_argument("--limit", type=int, default=10)
    r.set_defaults(func=recent)
    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()
