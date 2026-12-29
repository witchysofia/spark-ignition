#!/usr/bin/env python3
"""Active conversation mode state: wake resident to look at a room.

The hook/task delivery room must be updated by the platform layer;
this tool only owns state and due checks. Env: SPARK_IGNITION_DATA,
ACTIVE_CONVERSATION_STATE, STATE_INJECT_TOOL (optional producer).
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("SPARK_IGNITION_DATA", REPO / "data"))
STATE = Path(os.environ.get(
    "ACTIVE_CONVERSATION_STATE",
    DATA / "house" / "active-conversation" / "state.json"))


def load():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"enabled": False}


def save(data):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tool = os.environ.get("STATE_INJECT_TOOL")
    if tool:
        content = (f"on: {str(data.get('enabled', False)).lower()}\n"
                   f"room: {data.get('room', '')}\n"
                   f"interval-seconds: {data.get('interval_seconds', '')}\n"
                   f"expires: {data.get('expires_at', '')}")
        try:
            subprocess.run([sys.executable, tool, "report", "active-mode"],
                           input=content, text=True, capture_output=True,
                           timeout=10)
        except Exception:
            pass


def now():
    return datetime.now().astimezone()


def main(argv):
    cmd = argv[0] if argv else "status"
    data = load()
    if cmd == "on":
        if len(argv) < 2:
            print("usage: active.py on ROOM [SECONDS] [MINUTES]")
            return 1
        room = argv[1]
        secs = int(argv[2]) if len(argv) > 2 else 15
        mins = int(argv[3]) if len(argv) > 3 else 30
        start = now()
        data = {"enabled": True, "room": room, "interval_seconds": secs,
                "started_at": start.isoformat(), "last_wake_at": None,
                "expires_at": (start + timedelta(minutes=mins)).isoformat()}
        save(data)
        print(json.dumps(data, indent=2))
        return 0
    if cmd == "off":
        data["enabled"] = False
        save(data)
        print("off")
        return 0
    if cmd == "status":
        print(json.dumps(data, indent=2))
        return 0
    if cmd == "check":
        if not data.get("enabled"):
            print(json.dumps({"due": False, "reason": "off"}))
            return 0
        current = now()
        if datetime.fromisoformat(data["expires_at"]) <= current:
            data["enabled"] = False
            save(data)
            print(json.dumps({"due": False, "reason": "expired"}))
            return 0
        last = data.get("last_wake_at")
        if last and (current - datetime.fromisoformat(last)).total_seconds() < data["interval_seconds"]:
            print(json.dumps({"due": False, "reason": "waiting"}))
            return 0
        if "--dry" not in argv:
            data["last_wake_at"] = current.isoformat()
            save(data)
        print(json.dumps({"due": True, "room": data["room"],
                          "interval_seconds": data["interval_seconds"],
                          "expires_at": data["expires_at"]}))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
