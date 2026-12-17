#!/usr/bin/env python3
"""Report-only bootstrap diff. Never overwrites resident data."""
import argparse
import json
from pathlib import Path

EXPECTED_DIRS = [
    "diary", "library", "leisure", "mail", "associative", "backup",
    "changelog", "file-watch", "house", "prompt-watch", "reach-out",
    "states", "discord", "dashboard", "history", "letter-waking",
]

def report(target):
    target = Path(target)
    rows = []
    for name in EXPECTED_DIRS:
        path = target / name
        rows.append({"path": name, "exists": path.exists(), "action": "none"})
    return {"target": str(target), "writes": 0, "rows": rows}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    args = parser.parse_args()
    print(json.dumps(report(args.target), indent=2))

if __name__ == "__main__":
    main()
