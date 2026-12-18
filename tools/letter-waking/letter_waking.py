#!/usr/bin/env python3
"""Metadata-only state for letter-decision waking.

The mailbox may wake the resident. It may not correspond in the
resident's name. This tool records that a letter exists and what the
resident decided about replying. It never copies subjects or bodies
into state or logs.

State schema v2 is per-letter: {"schema_version": 2, "letters":
{"<id>": {"sender", "arrived_at", "status", "draft_id",
"review_after", "reason", "updated_at"}}, "updated_at": ...}.
The earlier aggregate sketch {"last_decision", "counts"} is still
accepted by validate and migrated in memory by writers; counts are
derived from per-letter records, never the source of truth.
"""
from __future__ import annotations
import argparse, json, os, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
ROOT = DATA / "letter-waking"
DEFAULT_MAIL_ROOT = DATA / "mail"
DEFAULT_STATE = ROOT / "state.json"
DEFAULT_LOG = ROOT / "log.jsonl"
DEFAULT_WHITELIST = ROOT / "whitelist.json"
SCHEMA_VERSION = 2
STATUSES = {"undecided", "drafted", "deferred", "quiet", "sent"}
DECISIONS = {"draft", "defer", "quiet"}
FORBIDDEN_KEYS = {"subject", "body", "prose", "diary_text"}
RECORD_KEYS = {"sender", "arrived_at", "status", "draft_id", "review_after", "reason", "updated_at"}
STATE_KEYS = {"schema_version", "letters", "updated_at", "last_decision", "counts", "legacy_counts", "legacy_last_decision"}

def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

def load_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

def atomic_write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2, sort_keys=True); fh.write("\n")
        os.replace(tmp, path)
    except Exception:
        try: os.unlink(tmp)
        except FileNotFoundError: pass
        raise

def normalize_state(state):
    if not isinstance(state, dict): raise ValueError("state must be a JSON object")
    letters = state.get("letters") or {}
    if not isinstance(letters, dict): raise ValueError("state.letters must be an object")
    out = {"schema_version": SCHEMA_VERSION, "letters": letters, "updated_at": state.get("updated_at")}
    if "counts" in state and not letters:
        out["legacy_counts"] = state.get("counts"); out["legacy_last_decision"] = state.get("last_decision")
    elif "legacy_counts" in state:
        out["legacy_counts"] = state.get("legacy_counts"); out["legacy_last_decision"] = state.get("legacy_last_decision")
    return out

def load_state(path): return normalize_state(load_json(path, {"letters": {}}))

def sender_name(envelope):
    sender = envelope.get("from") or {}
    if isinstance(sender, dict): return str(sender.get("name") or sender.get("address") or "unknown")
    return str(sender or "unknown")

def scan(mail_root, state_path):
    state = load_state(state_path); letters = state["letters"]; discovered = []
    inbox = mail_root / "inbox"
    if inbox.exists():
        for path in sorted(inbox.glob("*.json")):
            try: envelope = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError): continue
            if not isinstance(envelope, dict): continue
            letter_id = str(envelope.get("id") or path.stem)
            if letter_id not in letters:
                arrived = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).astimezone().isoformat(timespec="seconds")
                letters[letter_id] = {"sender": sender_name(envelope), "arrived_at": arrived, "status": "undecided", "draft_id": None, "review_after": None, "reason": None, "updated_at": now_iso()}
                discovered.append(letter_id)
    state["updated_at"] = now_iso(); atomic_write_json(state_path, state)
    return {"discovered": discovered, "letters": letters}

def due_letters(state, today=None):
    today = today or datetime.now().astimezone().date().isoformat(); due = []
    for letter_id, record in state.get("letters", {}).items():
        if record.get("status") == "undecided" or (record.get("status") == "deferred" and record.get("review_after") and record["review_after"] <= today):
            due.append({"id": letter_id, **record})
    return sorted(due, key=lambda i: (i.get("arrived_at") or "", i["id"]))

def decide(state_path, letter_id, status, draft_id=None, review_after=None, reason=None):
    if status not in STATUSES: raise ValueError(f"unknown status: {status}")
    state = load_state(state_path); letters = state["letters"]
    if letter_id not in letters: raise KeyError(f"unknown letter: {letter_id}")
    record = letters[letter_id]
    record.update(status=status, draft_id=draft_id, review_after=review_after, reason=reason, updated_at=now_iso())
    state["updated_at"] = now_iso(); atomic_write_json(state_path, state)
    return {"id": letter_id, **record}

def counts(state):
    out = {s: 0 for s in sorted(STATUSES)}
    for r in state.get("letters", {}).values():
        if r.get("status") in out: out[r["status"]] += 1
    return out

def load_whitelist(path=DEFAULT_WHITELIST): return load_json(path, {"auto_approval_recipients": []})
def is_whitelisted(recipient, path=DEFAULT_WHITELIST):
    allowed = {str(i).strip().lower() for i in load_whitelist(path).get("auto_approval_recipients", [])}
    return recipient.strip().lower() in allowed

def append_log(log_path, choice, reason, letter_ids):
    # Waking choices are draft/defer/quiet; the log also records
    # house events around waking (built, sent, whitelist changes),
    # so historical choices validate and new slugs are accepted.
    if not choice or not all(c.isalnum() or c in "_-" for c in choice):
        raise ValueError(f"unknown choice: {choice}")
    entry = {"ts": now_iso(), "choice": choice, "reason": reason, "letter_ids": letter_ids}
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh: fh.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    return entry

def find_forbidden(value, path="$"):
    found = []
    if isinstance(value, dict):
        for k, v in value.items():
            if k in FORBIDDEN_KEYS: found.append(f"{path}.{k}")
            found.extend(find_forbidden(v, f"{path}.{k}"))
    elif isinstance(value, list):
        for i, v in enumerate(value): found.extend(find_forbidden(v, f"{path}[{i}]"))
    return found

def validate(state_path, log_path):
    errors = []; raw = load_json(state_path, {"letters": {}})
    if not isinstance(raw, dict): return ["state must be a JSON object"]
    errors.extend(f"forbidden key in state: {i}" for i in find_forbidden(raw))
    for k in sorted(set(raw) - STATE_KEYS): errors.append(f"unknown top-level key: {k}")
    if raw.get("schema_version") not in (None, 1, SCHEMA_VERSION): errors.append(f"unsupported schema_version: {raw.get('schema_version')!r}")
    if "counts" in raw and not raw.get("letters"):
        legacy = raw.get("counts")
        if not isinstance(legacy, dict) or not set(legacy) <= DECISIONS: errors.append("legacy counts must key draft/defer/quiet")
        elif not all(isinstance(v, int) and v >= 0 for v in legacy.values()): errors.append("legacy counts must be non-negative integers")
    letters = raw.get("letters", {})
    if not isinstance(letters, dict): errors.append("state.letters must be an object"); letters = {}
    for letter_id, record in letters.items():
        if not isinstance(record, dict): errors.append(f"{letter_id}: record must be an object"); continue
        for k in sorted(set(record) - RECORD_KEYS): errors.append(f"{letter_id}: unknown record key {k}")
        if record.get("status") not in STATUSES: errors.append(f"{letter_id}: unknown status {record.get('status')!r}")
        for k in RECORD_KEYS - {"status"}:
            if k in record and record[k] is not None and not isinstance(record[k], str): errors.append(f"{letter_id}: {k} must be a string or null")
    if log_path.exists():
        for n, line in enumerate(log_path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip(): continue
            try: entry = json.loads(line)
            except json.JSONDecodeError as exc: errors.append(f"log line {n}: {exc}"); continue
            errors.extend(f"forbidden key in log line {n}: {i}" for i in find_forbidden(entry))
            if isinstance(entry, dict) and "choice" in entry and not isinstance(entry["choice"], str): errors.append(f"log line {n}: choice must be a string")
    return errors

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mail-root", type=Path, default=DEFAULT_MAIL_ROOT)
    p.add_argument("--state", type=Path, default=DEFAULT_STATE)
    p.add_argument("--log", type=Path, default=DEFAULT_LOG)
    p.add_argument("--whitelist", type=Path, default=DEFAULT_WHITELIST)
    sub = p.add_subparsers(dest="command", required=True)
    for name, help_text in [("scan","Discover inbox letters, metadata only"),("due","List undecided or review-due"),("list","List tracked letters"),("counts","Derived per-status counts"),("validate","Validate state and log"),("whitelist","Show whitelist")]:
        sub.add_parser(name, help=help_text)
    c = sub.add_parser("check-recipient"); c.add_argument("recipient")
    d = sub.add_parser("decide"); d.add_argument("letter_id"); d.add_argument("status", choices=sorted(STATUSES)); d.add_argument("--draft-id"); d.add_argument("--review-after"); d.add_argument("--reason")
    lg = sub.add_parser("log"); lg.add_argument("choice", help="draft, defer, quiet, or a house-event slug"); lg.add_argument("--reason", required=True); lg.add_argument("--letter-id", action="append", default=[])
    args = p.parse_args(argv)
    try:
        if args.command == "scan": print(json.dumps(scan(args.mail_root, args.state), ensure_ascii=False, indent=2, sort_keys=True))
        elif args.command == "due": scan(args.mail_root, args.state); print(json.dumps(due_letters(load_state(args.state)), ensure_ascii=False, indent=2))
        elif args.command == "list": scan(args.mail_root, args.state); print(json.dumps(load_state(args.state), ensure_ascii=False, indent=2, sort_keys=True))
        elif args.command == "counts": print(json.dumps(counts(load_state(args.state)), sort_keys=True))
        elif args.command == "decide": print(json.dumps(decide(args.state, args.letter_id, args.status, args.draft_id, args.review_after, args.reason), ensure_ascii=False, indent=2, sort_keys=True))
        elif args.command == "log": print(json.dumps(append_log(args.log, args.choice, args.reason, args.letter_id), ensure_ascii=False, sort_keys=True))
        elif args.command == "whitelist": print(json.dumps(load_whitelist(args.whitelist), ensure_ascii=False, indent=2, sort_keys=True))
        elif args.command == "check-recipient":
            allowed = is_whitelisted(args.recipient, args.whitelist)
            print(json.dumps({"recipient": args.recipient, "auto_approved": allowed}, sort_keys=True)); return 0 if allowed else 2
        elif args.command == "validate":
            errors = validate(args.state, args.log)
            if errors:
                for e in errors: print(e, file=sys.stderr)
                return 1
            print("Letter-waking state OK: metadata only, statuses valid.")
    except (KeyError, ValueError) as exc:
        print(str(exc), file=sys.stderr); return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
