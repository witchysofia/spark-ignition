#!/usr/bin/env python3
"""Night Shelf metadata index. Mechanical only; judgment writes.

Env: SPARK_IGNITION_DATA or NIGHT_SHELF_ROOT.
"""
import argparse
import json
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("SPARK_IGNITION_DATA", REPO / "data"))
ROOT = Path(os.environ.get("NIGHT_SHELF_ROOT", DATA / "dream-cycle"))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    log = sub.add_parser("log")
    log.add_argument("--date", required=True)
    log.add_argument("--choice", choices=["yes", "no"], required=True)
    log.add_argument("--source", default="")
    log.add_argument("--question", default="")
    log.add_argument("--art", default="")
    log.add_argument("--library", default="")
    sub.add_parser("status")
    args = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "entries").mkdir(exist_ok=True)
    (ROOT / "art").mkdir(exist_ok=True)
    index = ROOT / "index.jsonl"
    index.touch(exist_ok=True)
    if args.cmd == "log":
        if args.art and not (ROOT / args.art).exists() and not Path(args.art).exists():
            parser.error(f"art path does not exist: {args.art}")
        record = {"date": args.date, "choice": args.choice,
                  "source": args.source, "question": args.question,
                  "art": args.art, "library": args.library}
        with index.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(json.dumps(record, ensure_ascii=False))
    else:
        text = index.read_text(encoding="utf-8").strip()
        lines = text.splitlines() if text else []
        print(f"entries_dir={ROOT / 'entries'} art_dir={ROOT / 'art'} index_records={len(lines)}")
        for line in lines[-5:]:
            print(line)


if __name__ == "__main__":
    main()
