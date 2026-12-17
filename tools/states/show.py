#!/usr/bin/env python3
import os
"""Show an emotion state portrait.

Usage: show.py <slug>
Copies the state portrait to a fresh versioned filename under
states/render/ (chat caches by filename, so a new name each time
prevents stale renders) and prints the sandbox markdown to attach.
"""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

DATA = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
STATES = DATA / "states"


def main(argv):
    if len(argv) < 2:
        index = json.loads((STATES / "index.json").read_text(encoding="utf-8"))
        print("Slugs:", ", ".join(k for k, v in index.items() if v))
        return 2
    slug = argv[1]
    index = json.loads((STATES / "index.json").read_text(encoding="utf-8"))
    rel = index.get(slug)
    if not rel:
        print(f"No portrait for {slug!r}. Filled: "
              + ", ".join(k for k, v in index.items() if v), file=sys.stderr)
        return 1
    src = STATES / rel
    if not src.exists():
        src = STATES / Path(rel).name
    render = STATES / "render"
    render.mkdir(exist_ok=True)
    stamp = datetime.now(ZoneInfo(os.environ.get("SPARK_IGNITION_TZ", "UTC"))).strftime("%Y%m%d%H%M%S")
    dest = render / f"{slug}-{stamp}{src.suffix}"
    shutil.copy(src, dest)
    label = slug.replace("_", " ").title()
    print(f"![Resident {slug}](sandbox://workspace/house-repo/data/states/render/{dest.name})")
    print(f"Emotion: {label}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
