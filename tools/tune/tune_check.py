#!/usr/bin/env python3
"""Mechanical pre-checks for weekly Tune. Judgment stays resident.

Runs validators and surfaces stale pointers. Never reads diary,
letters, scratchpad, or private-room detail.
Env: SPARK_IGNITION_DATA, SPARK_IGNITION_HOME.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOME = Path(os.environ.get("SPARK_IGNITION_HOME", Path.home()))
DATA = Path(os.environ.get("SPARK_IGNITION_DATA", REPO / "data"))


def run(label, cmd):
    print(f"## {label}")
    if not Path(cmd[1]).exists():
        print(f"missing tool: {cmd[1]}\n")
        return
    proc = subprocess.run(cmd, text=True, capture_output=True, timeout=120,
                          env=dict(os.environ, SPARK_IGNITION_DATA=str(DATA)))
    print((proc.stdout + proc.stderr).strip() or "(no output)")
    print(f"exit={proc.returncode}\n")


def state_slices():
    print("## state slices")
    store = DATA / "house" / "state-inject" / "store.json"
    if not store.exists():
        print("missing state-inject store\n")
        return
    try:
        data = json.loads(store.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"unreadable store: {exc}\n")
        return
    now = datetime.now(timezone.utc)
    slices = data.get("slices", data) if isinstance(data, dict) else {}
    if isinstance(slices, dict):
        for name, value in sorted(slices.items()):
            updated = expires = ""
            if isinstance(value, dict):
                updated = str(value.get("updated", ""))
                expires = str(value.get("expires", value.get("expiry", "")))
            elif isinstance(value, str):
                for line in value.splitlines():
                    if line.startswith("updated:"):
                        updated = line.split(":", 1)[1].strip()
                    if line.startswith(("expires:", "expiry:")):
                        expires = line.split(":", 1)[1].strip()
            flag = ""
            if expires:
                try:
                    when = datetime.fromisoformat(expires.replace("Z", "+00:00"))
                    if when.tzinfo is None:
                        when = when.replace(tzinfo=timezone.utc)
                    if when < now:
                        flag = " EXPIRED"
                except ValueError:
                    flag = " BAD-EXPIRY"
            if not updated:
                flag += " UNDATED"
            print(f"- {name}: updated={updated or '?'} expires={expires or '-'}{flag}")
    print()


def dated_pointers():
    print("## dated pointers to eyeball")
    files = [HOME / n for n in ("AGENTS.md", "MEMORY.md", "USER.md")]
    files.append(DATA / "house" / "CONTEXT.md")
    pattern = re.compile(r"\b(20\d\d-\d\d-\d\d)\b")
    today = datetime.now().date().isoformat()
    print(f"today={today}")
    for path in files:
        if not path.exists():
            print(f"- missing {path.name}")
            continue
        dates = sorted(set(pattern.findall(
            path.read_text(encoding="utf-8", errors="ignore"))))
        past = [d for d in dates if d < today]
        print(f"- {path.name}: {len(dates)} dated mentions, {len(past)} before today")
    print()


def main():
    print("# Tune mechanical pre-check")
    print(f"ran_at={datetime.now().astimezone().isoformat()}\n")
    run("library validate", [sys.executable, str(REPO / "tools/library/library.py"), "validate"])
    run("learnings validate", [sys.executable, str(REPO / "tools/learnings/learnings.py"), "validate"])
    run("file-watch check", [sys.executable, str(REPO / "tools/file-watch/file_watch.py"), "check"])
    state_slices()
    dated_pointers()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
