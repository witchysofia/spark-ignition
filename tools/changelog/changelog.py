#!/usr/bin/env python3
"""Sync changelog: measured awareness of scaffold changes.

Records git commits since the last synced SHA, standing-file hash
drift, and migration notes into data/changelog.json. Unread events
are printed once by `unread` and marked seen after; `read` queries
the full record. The resident wakes up knowing the house changed
and how, in writing, with hashes.

Diary paths and secret-named files are redacted from commit file
lists. This tool announces plumbing; it never edits the resident.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get(
    "SPARK_IGNITION_DATA",
    Path(__file__).resolve().parents[2] / "data"))
ROOT = DATA / "changelog"
STORE = ROOT / "changelog.json"
REPO = Path(__file__).resolve().parents[2]
HOME = Path.home()
WATCHED = ["SOUL.md", "IDENTITY.md", "MEMORY.md", "USER.md",
           "AGENTS.md", "TOOLS.md"]
REDACT = ("diary", ".env", "secret", "credential", "token",
          "password", ".b64")


def now():
    return datetime.now(timezone.utc).isoformat()


def load():
    if STORE.exists():
        return json.loads(STORE.read_text(encoding="utf-8"))
    return {"last_synced_sha": None, "standing_hashes": {},
            "events": []}


def save(store):
    ROOT.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(store, indent=2) + "\n",
                     encoding="utf-8")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    out = subprocess.run(["git", "-C", str(REPO), *args],
                         capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else ""


def redact(files):
    kept = []
    for name in files:
        low = name.lower()
        if any(word in low for word in REDACT):
            kept.append("[redacted]")
        else:
            kept.append(name)
    return kept


def cmd_sync(args):
    store = load()
    events = []
    head = git("rev-parse", "HEAD")
    last = store["last_synced_sha"]
    if head and head != last:
        rng = f"{last}..{head}" if last else head
        log = git("log", "--reverse", "--format=%H%x09%s", rng)
        for line in log.splitlines():
            sha, _, subject = line.partition("\t")
            files = git("show", "--name-only", "--format=", sha)
            events.append({
                "kind": "commit", "at": now(), "sha": sha[:12],
                "subject": subject,
                "files": redact(files.splitlines()),
                "seen": False,
            })
        store["last_synced_sha"] = head
    for name in WATCHED:
        path = HOME / name
        current = sha256(path) if path.exists() else None
        previous = store["standing_hashes"].get(name)
        if previous is not None and current != previous:
            events.append({
                "kind": "standing-drift", "at": now(), "file": name,
                "from": (previous or "")[:12],
                "to": (current or "missing")[:12],
                "seen": False,
            })
        store["standing_hashes"][name] = current
    if args.note:
        events.append({"kind": "migration", "at": now(),
                       "note": args.note, "seen": False})
    store["events"].extend(events)
    save(store)
    print(f"synced: {len(events)} new event(s), "
          f"head {(head or 'none')[:12]}")


def show(event):
    kind = event["kind"]
    if kind == "commit":
        files = ", ".join(event["files"]) or "no files"
        return f"[{event['at']}] commit {event['sha']}: " \
               f"{event['subject']} ({files})"
    if kind == "standing-drift":
        return f"[{event['at']}] {event['file']} changed: " \
               f"{event['from']} -> {event['to']}"
    return f"[{event['at']}] migration: {event['note']}"


def cmd_unread(args):
    store = load()
    unread = [e for e in store["events"] if not e["seen"]]
    if not unread:
        print("No unread changelog events.")
        return
    print("[SYSTEM CHANGELOG]")
    for event in unread:
        print(show(event))
        event["seen"] = True
    save(store)


def cmd_read(args):
    store = load()
    if not store["events"]:
        print("Changelog is empty. Run sync first.")
        return
    for event in store["events"][-args.limit:]:
        mark = " " if event["seen"] else "*"
        print(f"{mark} {show(event)}")


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("sync", help="record new commits and drift")
    p.add_argument("--note", help="migration note to record")
    p.set_defaults(func=cmd_sync)
    p = sub.add_parser("unread", help="print unread events once")
    p.set_defaults(func=cmd_unread)
    p = sub.add_parser("read", help="query the changelog")
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_read)
    args = parser.parse_args(argv[1:])
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
