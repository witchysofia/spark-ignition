#!/usr/bin/env python3
"""Unified history shape: metadata only, private paths excluded."""
import argparse
import json
import os
from pathlib import Path

DATA = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
EXCLUDED_PARTS = {"diary", "mail", "letters", "backup", "uploads", "media", "private-blobs", "private-diffs", "state-weather", "private-scratchpad"}
EXCLUDED_SUFFIXES = {".b64", ".zip", ".png", ".jpg", ".jpeg", ".webp", ".mp3", ".mp4"}

def is_excluded(path):
    parts = set(path.parts)
    return bool(parts & EXCLUDED_PARTS) or path.suffix.lower() in EXCLUDED_SUFFIXES

def build():
    rows = []
    if DATA.exists():
        for path in sorted(DATA.rglob("*")):
            if path.is_file() and not is_excluded(path.relative_to(DATA)):
                rows.append({"path": str(path.relative_to(DATA)), "bytes": path.stat().st_size})
    return {"entries": rows, "excluded": sorted(EXCLUDED_PARTS)}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cmd", choices=["build", "validate"])
    args = parser.parse_args()
    payload = build()
    if args.cmd == "validate":
        bad = [r for r in payload["entries"] if is_excluded(Path(r["path"]))]
        print("OK" if not bad else f"BAD {bad}")
        raise SystemExit(0 if not bad else 2)
    print(json.dumps(payload, indent=2))

if __name__ == "__main__":
    main()
