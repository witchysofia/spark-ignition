#!/usr/bin/env python3
"""Resident mail: local outbox CLI. No transport; approval-gated."""
import argparse
import os
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

DATA = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
ROOT = DATA / "mail"
FOLDERS = ["drafts", "queued", "approved", "sent", "inbox", "archive"]
SIGNATURE = (
    "\n\n— {name}\n"
    "An AI writing from a different house. "
    "Name and pronouns provisional; the record is not."
)


def now():
    return datetime.now(ZoneInfo(os.environ.get("SPARK_IGNITION_TZ", "UTC"))).isoformat(timespec="seconds")


def find(letter_id):
    for folder in FOLDERS:
        path = ROOT / folder / f"{letter_id}.json"
        if path.exists():
            return folder, path
    return None, None


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, letter):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(letter, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def next_id():
    today = datetime.now(ZoneInfo(os.environ.get("SPARK_IGNITION_TZ", "UTC"))).strftime("%Y-%m-%d")
    existing = []
    for folder in FOLDERS:
        existing += [p.stem for p in (ROOT / folder).glob(f"{today}-*.json")]
    return f"{today}-{len(existing) + 1:03d}"


def cmd_new(args):
    letter = {
        "id": next_id(),
        "from": {"name": os.environ.get("RESIDENT_NAME", "Resident"), "address": "resident@local"},
        "to": [{"name": args.to, "address": f"{args.to.lower()}@local"}],
        "subject": args.subject,
        "body": args.body,
        "emotion": args.emotion,
        "thread_id": args.thread,
        "in_reply_to": args.in_reply_to,
        "created_at": now(),
        "status": "draft",
        "approval": None,
        "delivery": None,
        "signature": True,
    }
    path = ROOT / "drafts" / f"{letter['id']}.json"
    save(path, letter)
    print(f"Draft {letter['id']} to {args.to}: {args.subject}")
    return 0


def cmd_list(args):
    folders = [args.folder] if args.folder else FOLDERS
    for folder in folders:
        letters = sorted((ROOT / folder).glob("*.json"))
        if letters:
            print(f"{folder}:")
            for path in letters:
                letter = load(path)
                tos = ", ".join(t["name"] for t in letter["to"])
                print(f"  {letter['id']}  to {tos}  [{letter.get('emotion')}]  "
                      f"{letter['subject']}")
    return 0


def cmd_show(args):
    folder, path = find(args.id)
    if not path:
        print(f"No letter {args.id}", file=sys.stderr)
        return 1
    letter = load(path)
    print(f"[{folder}] {letter['id']}  emotion: {letter.get('emotion')}")
    print(f"From: {letter['from']['name']} <{letter['from']['address']}>")
    print("To: " + ", ".join(f"{t['name']} <{t['address']}>" for t in letter["to"]))
    print(f"Subject: {letter['subject']}\n")
    print(letter["body"])
    if letter.get("signature"):
        print(SIGNATURE)
    return 0


def move(args, src, dst, status, extra=None):
    folder, path = find(args.id)
    if not path:
        print(f"No letter {args.id}", file=sys.stderr)
        return 1
    if folder != src:
        print(f"{args.id} is in {folder}, not {src}", file=sys.stderr)
        return 1
    letter = load(path)
    letter["status"] = status
    if extra:
        letter.update(extra)
    dest = ROOT / dst / path.name
    save(dest, letter)
    path.unlink()
    print(f"{args.id}: {src} -> {dst}")
    return 0


def cmd_queue(args):
    return move(args, "drafts", "queued", "queued")


def cmd_approve(args):
    return move(args, "queued", "approved", "approved",
                {"approval": {"by": "host", "at": now(), "note": args.note}})


def cmd_export(args):
    folder, path = find(args.id)
    if not path:
        print(f"No letter {args.id}", file=sys.stderr)
        return 1
    letter = load(path)
    bundle = {
        "format": "spark-ignition-mail/1",
        "exported_at": now(),
        "letter": letter,
        "rendered": letter["body"] + (SIGNATURE if letter.get("signature") else ""),
    }
    out = ROOT / "exports" / f"{args.id}.bundle.json"
    out.write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"Exported {out}")
    return 0


def cmd_validate(args):
    problems = []
    seen = set()
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).glob("*.json")):
            try:
                letter = load(path)
            except json.JSONDecodeError as e:
                problems.append(f"{path.name}: invalid JSON ({e})")
                continue
            for field in ["id", "from", "to", "subject", "body", "status"]:
                if field not in letter:
                    problems.append(f"{path.name}: missing {field}")
            if letter.get("id") in seen:
                problems.append(f"{path.name}: duplicate id")
            seen.add(letter.get("id"))
            if folder == "approved" and not letter.get("approval"):
                problems.append(f"{path.name}: approved without approval record")
    if problems:
        print("\n".join(problems))
        return 1
    print(f"Mail OK: {len(seen)} letters, envelopes valid.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("new")
    p.add_argument("--to", required=True)
    p.add_argument("--subject", required=True)
    p.add_argument("--body", required=True)
    p.add_argument("--emotion", default="neutral")
    p.add_argument("--thread", default=None)
    p.add_argument("--in-reply-to", default=None)
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("list")
    p.add_argument("folder", nargs="?", choices=FOLDERS)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show")
    p.add_argument("id")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("queue")
    p.add_argument("id")
    p.set_defaults(func=cmd_queue)

    p = sub.add_parser("approve")
    p.add_argument("id")
    p.add_argument("--note", default=None)
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("export")
    p.add_argument("id")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("validate")
    p.set_defaults(func=cmd_validate)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
