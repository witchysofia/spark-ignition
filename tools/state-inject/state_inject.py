#!/usr/bin/env python3
"""Structured state injection into turn-injected host files.

Markers RESIDENT-STATE, nested slices per owner. Pointers/shape only,
never private content: host files may inject into every room.
Commands: set|report SLICE (stdin) | clear SLICE | show [SLICE] |
expire | caretaker | seed
Env: STATE_INJECT_HOSTS (colon-separated), STATE_INJECT_STORE,
SPARK_IGNITION_DATA.
"""
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("SPARK_IGNITION_DATA", REPO / "data"))
BEGIN = "<!-- RESIDENT-STATE:BEGIN -->"
END = "<!-- RESIDENT-STATE:END -->"
STORE = Path(os.environ.get(
    "STATE_INJECT_STORE", DATA / "house" / "state-inject" / "store.json"))


def hosts():
    env = os.environ.get("STATE_INJECT_HOSTS") or os.environ.get("STATE_INJECT_FILE")
    if env:
        return [Path(p).expanduser() for p in env.split(":") if p]
    return [Path.home() / "memory" / "groups" / "INDEX.md"]


def read_first():
    for path in hosts():
        if path.exists():
            return path.read_text(encoding="utf-8")
    return ""


def block(text):
    match = re.search(re.escape(BEGIN) + r"(.*?)" + re.escape(END), text, re.S)
    return match.group(1) if match else None


def slices(text):
    return dict(re.findall(
        r"<!-- slice:([\w-]+) -->\n(.*?)\n<!-- /slice:\1 -->",
        block(text) or "", re.S))


def render(data):
    inner = "\n".join(
        f"<!-- slice:{k} -->\n{v.strip()}\n<!-- /slice:{k} -->"
        for k, v in sorted(data.items()) if v.strip())
    return f"{BEGIN}\n{inner}\n{END}" if inner else f"{BEGIN}\n{END}"


def put(data):
    new = render(data)
    for path in hosts():
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        if block(text) is None:
            head, _, tail = text.partition("\n")
            text = (head + "\n\n## Live state (structured, pointers only)\n\n"
                    + new + "\n\n" + tail)
        else:
            text = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END),
                          new, text, count=1, flags=re.S)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("r+", encoding="utf-8") as handle:
                handle.seek(0)
                handle.write(text)
                handle.truncate()
        except (PermissionError, FileNotFoundError):
            path.write_text(text, encoding="utf-8")


def load_store():
    if STORE.exists():
        try:
            return json.loads(STORE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_store(data):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n",
                     encoding="utf-8")


def caretaker():
    data = load_store()
    now = datetime.now().astimezone()
    changed = False
    for key, value in list(data.items()):
        match = re.search(r"^expires:\s*(\S+)", value, re.M)
        if match:
            try:
                if datetime.fromisoformat(match.group(1)) < now:
                    del data[key]
                    changed = True
            except ValueError:
                pass
    if changed:
        save_store(data)
    put(data)
    return data


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    cmd = argv[0]
    if cmd in ("set", "report") and len(argv) > 1:
        content = sys.stdin.read().strip()
        if "updated:" not in content:
            content += f"\nupdated: {datetime.now().astimezone().isoformat(timespec='seconds')}"
        store = load_store()
        store[argv[1]] = content
        save_store(store)
        put(store)
        print(f"reported {argv[1]}")
        return 0
    if cmd == "caretaker":
        caretaker()
        print("caretaker ok")
        return 0
    if cmd == "seed":
        data = slices(read_first())
        save_store(data)
        put(data)
        print(f"seeded {len(data)} slices")
        return 0
    if cmd == "clear" and len(argv) > 1:
        store = load_store()
        store.pop(argv[1], None)
        save_store(store)
        put(store)
        print(f"cleared {argv[1]}")
        return 0
    if cmd == "show":
        data = load_store() or slices(read_first())
        if len(argv) > 1:
            print(data.get(argv[1], ""))
        else:
            for key, value in sorted(data.items()):
                print(f"[{key}]\n{value}\n")
        return 0
    if cmd == "expire":
        before = set(load_store())
        after = set(caretaker())
        gone = sorted(before - after)
        print("expired " + ", ".join(gone) if gone else "none expired")
        return 0
    print("unknown")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
