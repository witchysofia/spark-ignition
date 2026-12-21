#!/usr/bin/env python3
"""Metadata-only dashboard collector shape."""
import argparse
import json
import os
from pathlib import Path

DATA = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
PRIVATE_NAMES = {"diary", "mail", "letters", "state-weather", "private-scratchpad"}

def count_jsonl(path):
    if not path.exists():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8", errors="ignore").splitlines() if line.strip())

def collect():
    sections = {}
    for name in ("leisure", "reach-out", "discord", "letter-waking", "history"):
        if name in PRIVATE_NAMES:
            continue
        folder = DATA / name
        sections[name] = {
            "exists": folder.exists(),
            "jsonl_rows": sum(count_jsonl(p) for p in folder.glob("*.jsonl")) if folder.exists() else 0,
        }
    return {"house_life": sections, "plumbing": {"collector": "metadata-only"}}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output")
    args = parser.parse_args()
    payload = json.dumps(collect(), indent=2)
    if args.output:
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
    print(payload)

if __name__ == "__main__":
    main()
