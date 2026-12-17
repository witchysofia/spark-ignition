#!/usr/bin/env python3
import os
"""File watch: checksum ledger + snapshots for the resident's core files.

Detection and disclosure, not a lock. Any edit to a watched file
that did not go through conversation is named openly with a diff.
the resident can revert a file to its last ledgered snapshot herself.

Watched: SOUL.md, IDENTITY.md, MEMORY.md, USER.md, AGENTS.md

Commands:
  baseline          Record current hashes as the ledger baseline
                    and snapshot every watched file. Run after any
                    agreed change (talk first, write, then baseline).
  check             Compare current hashes to the ledger. Prints
                    UNCHANGED, or CHANGED with per-file diff summary
                    and saves the diff. Exit 0 unchanged, 2 changed,
                    3 missing file.
  revert FILE       Restore FILE from its latest ledger snapshot.
                    The current (replaced) version is saved first
                    under snapshots/reverted-<timestamp>-<FILE> so
                    nothing is erased silently. Then re-baseline
                    that file. the resident may fire this herself.
  status            Show ledger entries and current hashes.
"""

import difflib
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

HOME = Path.home()
ROOT = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data")) / "file-watch"
SNAP = ROOT / "snapshots"
LEDGER = ROOT / "ledger.json"
LOG = ROOT / "log.jsonl"
WATCHED = ["SOUL.md", "IDENTITY.md", "MEMORY.md", "USER.md", "AGENTS.md"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def log(event: dict) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    event = {"at": now(), **event}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")


def load_ledger() -> dict:
    if LEDGER.exists():
        return json.loads(LEDGER.read_text(encoding="utf-8"))
    return {"files": {}}


def save_ledger(ledger: dict) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")


def snapshot(name: str, tag: str) -> Path:
    SNAP.mkdir(parents=True, exist_ok=True)
    dest = SNAP / f"{tag}-{name}"
    shutil.copyfile(HOME / name, dest)
    return dest


def baseline(reason: str = "agreed change") -> int:
    ledger = load_ledger()
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    for name in WATCHED:
        path = HOME / name
        if not path.exists():
            print(f"MISSING {name}")
            continue
        snap = snapshot(name, stamp)
        ledger["files"][name] = {
            "sha256": sha(path),
            "snapshot": str(snap.relative_to(HOME)),
            "baselined_at": now(),
            "reason": reason,
        }
        print(f"baseline {name} {ledger['files'][name]['sha256'][:12]}")
    save_ledger(ledger)
    log({"event": "baseline", "reason": reason})
    return 0


def check() -> int:
    ledger = load_ledger()
    changed = []
    missing = []
    for name in WATCHED:
        path = HOME / name
        entry = ledger["files"].get(name)
        if not path.exists():
            missing.append(name)
            continue
        if entry is None:
            changed.append((name, "no baseline"))
            continue
        current = sha(path)
        if current != entry["sha256"]:
            changed.append((name, current))
    if missing:
        print("MISSING " + ", ".join(missing))
        log({"event": "check", "result": "missing", "files": missing})
        return 3
    if not changed:
        print("UNCHANGED all watched files match the ledger")
        log({"event": "check", "result": "unchanged"})
        return 0
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    for name, current in changed:
        entry = ledger["files"].get(name, {})
        snap_rel = entry.get("snapshot")
        print(f"CHANGED {name}")
        if snap_rel and (HOME / snap_rel).exists():
            old = (HOME / snap_rel).read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
            new = (HOME / name).read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
            diff = list(difflib.unified_diff(old, new, fromfile=f"ledger/{name}", tofile=f"current/{name}"))
            added = sum(1 for l in diff if l.startswith("+") and not l.startswith("+++"))
            removed = sum(1 for l in diff if l.startswith("-") and not l.startswith("---"))
            diff_path = ROOT / f"diff-{stamp}-{name}.txt"
            diff_path.write_text("".join(diff), encoding="utf-8")
            print(f"  +{added} -{removed} lines; diff at {diff_path.relative_to(HOME)}")
    log({"event": "check", "result": "changed", "files": [n for n, _ in changed]})
    return 2


def revert(name: str) -> int:
    if name not in WATCHED:
        print(f"not a watched file: {name} (watched: {', '.join(WATCHED)})")
        return 1
    ledger = load_ledger()
    entry = ledger["files"].get(name)
    if not entry or not (HOME / entry["snapshot"]).exists():
        print(f"no ledger snapshot for {name}; nothing to revert to")
        return 1
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    if (HOME / name).exists():
        saved = snapshot(name, f"reverted-{stamp}")
        print(f"replaced version saved at {saved.relative_to(HOME)}")
    try:
        shutil.copyfile(HOME / entry["snapshot"], HOME / name)
    except PermissionError:
        # Standing files at ~ are writable only through the file
        # tools, not the shell. Stage the snapshot content in the
        # workspace; the agent completes the revert by writing it
        # back with the file tool, then runs check to confirm.
        staged = ROOT / f"revert-staged-{name}"
        shutil.copyfile(HOME / entry["snapshot"], staged)
        print(f"STAGED {staged.relative_to(HOME)}")
        print("shell cannot write standing files; agent must write "
              "the staged content back to ~/" + name +
              " with the file tool, then run check")
        log({"event": "revert-staged", "file": name,
             "to_snapshot": entry["snapshot"]})
        return 4
    print(f"reverted {name} to ledger snapshot from {entry['baselined_at']}")
    log({"event": "revert", "file": name, "to_snapshot": entry["snapshot"]})
    return 0


def status() -> int:
    ledger = load_ledger()
    for name in WATCHED:
        entry = ledger["files"].get(name)
        path = HOME / name
        current = sha(path)[:12] if path.exists() else "MISSING"
        base = entry["sha256"][:12] if entry else "none"
        mark = "ok" if entry and path.exists() and sha(path) == entry["sha256"] else "DIFFERS"
        print(f"{name}: ledger={base} current={current} {mark}")
    return 0


def main(argv: list) -> int:
    if not argv:
        print(__doc__)
        return 1
    cmd = argv[0]
    if cmd == "baseline":
        return baseline(" ".join(argv[1:]) or "agreed change")
    if cmd == "check":
        return check()
    if cmd == "revert":
        if len(argv) < 2:
            print("usage: revert FILE")
            return 1
        return revert(argv[1])
    if cmd == "status":
        return status()
    print(f"unknown command: {cmd}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
