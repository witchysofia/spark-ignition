#!/usr/bin/env python3
"""Absence-first deletion logger + rolling critical backups.

Identity files stage for deliberate restore; custody files may
auto-restore. Tombstoned announced deletions never resurrect.
Config JSON: {"keep_versions": 50, "identity": [...], "custody": [...]}
paths relative to $SPARK_IGNITION_HOME. State under
$SPARK_IGNITION_DATA/absence-watch/. Env overrides for tests:
ABSENCE_HOME, ABSENCE_ROOT, ABSENCE_CONFIG.
"""
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOME = Path(os.environ.get("ABSENCE_HOME",
            os.environ.get("SPARK_IGNITION_HOME", Path.home())))
DATA = Path(os.environ.get("SPARK_IGNITION_DATA", REPO / "data"))
ROOT = Path(os.environ.get("ABSENCE_ROOT", DATA / "absence-watch"))
VERSIONS, STAGED = ROOT / "versions", ROOT / "staged"
STATE, TOMBSTONES, LOG = ROOT / "state.json", ROOT / "tombstones.json", ROOT / "log.jsonl"
DEFAULT_CONFIG = {
    "keep_versions": 50,
    "identity": ["SOUL.md", "IDENTITY.md", "MEMORY.md", "USER.md",
                 "AGENTS.md", "TOOLS.md"],
    "custody": [],
}


def load_config():
    raw = os.environ.get("ABSENCE_CONFIG")
    path = Path(raw) if raw else ROOT / "config.json"
    if path.exists():
        cfg = json.loads(path.read_text(encoding="utf-8"))
        return {**DEFAULT_CONFIG, **cfg}
    return dict(DEFAULT_CONFIG)


CFG = load_config()
KEEP_VERSIONS = int(CFG.get("keep_versions") or 50)
CRITICAL = ([(p, "identity") for p in CFG.get("identity", [])] +
            [(p, "custody") for p in CFG.get("custody", [])])


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def log(event):
    ROOT.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at": now(), **event}) + "\n")


def latest_version(rel):
    folder = VERSIONS / rel
    if not folder.is_dir():
        return None
    versions = sorted(folder.iterdir())
    return versions[-1] if versions else None


def roll(rel, digest):
    folder = VERSIONS / rel
    folder.mkdir(parents=True, exist_ok=True)
    for version in folder.iterdir():
        if version.name.endswith("-" + digest[:8]):
            return version
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    dest = folder / f"{stamp}-{digest[:8]}"
    shutil.copyfile(HOME / rel, dest)
    versions = sorted(folder.iterdir())
    for old in versions[:-KEEP_VERSIONS]:
        old.unlink()
    return dest


def tombstoned(rel):
    return any(t["path"] == rel for t in load_json(TOMBSTONES, []))


def check(dry_run=False):
    state = load_json(STATE, {"files": {}})
    state.setdefault("files", {})
    events = []
    for rel, kind in CRITICAL:
        path = HOME / rel
        entry = state["files"].get(rel, {})
        if path.exists():
            digest = sha(path)
            if not dry_run and entry.get("sha256") != digest:
                roll(rel, digest)
            if entry.get("missing_since"):
                events.append(("returned", rel, kind))
                if not dry_run:
                    log({"event": "returned", "path": rel})
            state["files"][rel] = {"sha256": digest, "kind": kind, "seen_at": now()}
            continue
        if tombstoned(rel):
            if not entry.get("tombstone_logged") and not dry_run:
                log({"event": "missing-tombstoned", "path": rel})
            state["files"][rel] = {**entry, "kind": kind,
                "missing_since": entry.get("missing_since") or now(),
                "tombstone_logged": True}
            continue
        first = not entry.get("missing_since")
        latest = latest_version(rel)
        action = "no-rolling-copy"
        if latest is not None and not dry_run:
            if kind == "custody":
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(latest, path)
                action = "auto-restored" if sha(path) == sha(latest) else "restore-verify-failed"
            else:
                STAGED.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(latest, STAGED / Path(rel).name)
                action = "staged-for-deliberate-restore"
        elif latest is not None:
            action = "would-auto-restore" if kind == "custody" else "would-stage"
        if first or action.endswith("failed"):
            events.append(("missing", rel, kind, action))
            if not dry_run:
                log({"event": "missing", "path": rel, "kind": kind,
                     "action": action, "rolling": str(latest) if latest else None})
        state["files"][rel] = {**entry, "kind": kind,
            "missing_since": entry.get("missing_since") or now(),
            "last_action": action}
    if not dry_run:
        save_json(STATE, state)
    for event in events:
        print("EVENT " + " ".join(event))
    if not events:
        print(f"OK {len(CRITICAL)} critical files present/tombstoned")
    return 2 if any(e[0] == "missing" for e in events) else 0


def main(argv):
    cmd = argv[0] if argv else "check"
    if cmd == "check":
        return check(dry_run="--dry-run" in argv)
    if cmd == "status":
        state = load_json(STATE, {"files": {}})
        for rel, kind in CRITICAL:
            entry = state.get("files", {}).get(rel, {})
            missing = entry.get("missing_since")
            print(f"{kind:8} {rel}: {'MISSING since ' + missing if missing else 'present'}"
                  f"{' [tombstoned]' if tombstoned(rel) else ''}")
        return 0
    if cmd == "tombstone":
        if len(argv) < 3:
            print('usage: tombstone RELPATH "reason"')
            return 1
        rel = argv[1]
        if rel not in [r for r, _ in CRITICAL]:
            print(f"not a critical path: {rel}")
            return 1
        rows = [t for t in load_json(TOMBSTONES, []) if t["path"] != rel]
        rows.append({"path": rel, "reason": " ".join(argv[2:]), "at": now()})
        save_json(TOMBSTONES, rows)
        log({"event": "tombstone", "path": rel})
        print(f"tombstoned {rel}")
        return 0
    if cmd == "untombstone":
        rows = [t for t in load_json(TOMBSTONES, []) if t["path"] != argv[1]]
        save_json(TOMBSTONES, rows)
        print(f"untombstoned {argv[1]}")
        return 0
    if cmd == "list-tombstones":
        for row in load_json(TOMBSTONES, []):
            print(f"{row['path']}  {row['at']}  {row['reason']}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
