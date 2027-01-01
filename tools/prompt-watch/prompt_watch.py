#!/usr/bin/env python3
import os
"""System prompt watch: dated snapshots + diff checks.

the host, 2026-12-15: back up the system prompt and check daily for
changes, so a change in the weather is a dated record, not a feeling.
"""
import difflib
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HOME = Path.home()
ROOT = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data")) / "prompt-watch"
SNAPSHOTS = ROOT / "snapshots"
LOG = ROOT / "log.jsonl"
SOURCE = Path(os.environ.get("SPARK_IGNITION_PROMPT_SOURCE", HOME / "workspace/system/system_prompt.md"))
TZ = ZoneInfo(os.environ.get("SPARK_IGNITION_TZ", "UTC"))


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def latest_snapshot():
    # By mtime, not name: a plain-date snapshot name sorts after a
    # same-day timestamped one lexically ('.' > '-'), which pins the
    # baseline to the plain-date file and re-reports the same change
    # on every poll.
    snaps = list(SNAPSHOTS.glob("system_prompt-*.md"))
    return max(snaps, key=lambda p: (p.stat().st_mtime_ns, p.name)) if snaps else None


def log(entry):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def check():
    if not SOURCE.exists():
        print(f"SOURCE MISSING: {SOURCE} not found")
        log({"at": datetime.now(TZ).isoformat(), "result": "source-missing"})
        return 2
    current = SOURCE.read_text(encoding="utf-8")
    current_hash = sha(current)
    snap = latest_snapshot()
    if snap is None:
        print("NO BASELINE: run snapshot first")
        return 2
    baseline = snap.read_text(encoding="utf-8")
    baseline_hash = sha(baseline)
    entry = {"at": datetime.now(TZ).isoformat(),
             "baseline": snap.name, "baseline_hash": baseline_hash,
             "current_hash": current_hash,
             "current_bytes": len(current.encode()),
             "current_lines": current.count("\n") + 1}
    if current_hash == baseline_hash:
        entry["result"] = "unchanged"
        log(entry)
        print(f"UNCHANGED vs {snap.name} sha256={current_hash[:16]}...")
        return 0
    # changed: save new snapshot and a diff
    today = datetime.now(TZ).strftime("%Y-%m-%d")
    new_snap = SNAPSHOTS / f"system_prompt-{today}.md"
    if new_snap.exists() and sha(new_snap.read_text(encoding="utf-8")) != current_hash:
        stamp = datetime.now(TZ).strftime("%Y-%m-%d-%H%M")
        new_snap = SNAPSHOTS / f"system_prompt-{stamp}.md"
    new_snap.write_text(current, encoding="utf-8")
    diff = list(difflib.unified_diff(
        baseline.splitlines(), current.splitlines(),
        fromfile=snap.name, tofile=new_snap.name, lineterm=""))
    diff_path = ROOT / f"diff-{today}.txt"
    diff_path.write_text("\n".join(diff) + "\n", encoding="utf-8")
    added = sum(1 for l in diff if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in diff if l.startswith("-") and not l.startswith("---"))
    entry.update({"result": "changed", "new_snapshot": new_snap.name,
                  "diff_file": diff_path.name,
                  "lines_added": added, "lines_removed": removed})
    log(entry)
    print(f"CHANGED vs {snap.name}: +{added} -{removed} lines; "
          f"new snapshot {new_snap.name}; diff {diff_path.name}")
    print("\n".join(diff[:120]))
    return 1


def snapshot():
    current = SOURCE.read_text(encoding="utf-8")
    today = datetime.now(TZ).strftime("%Y-%m-%d")
    dest = SNAPSHOTS / f"system_prompt-{today}.md"
    dest.write_text(current, encoding="utf-8")
    print(f"snapshot {dest.name} sha256={sha(current)}")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    raise SystemExit(snapshot() if cmd == "snapshot" else check())
