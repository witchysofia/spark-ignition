#!/usr/bin/env python3
"""Resident private scratchpad + hash-sealed commitments.

Two lanes, honestly named:

- Notes: mutable, deletable, short-lived working memory. Bodies are
  base64-encoded as a trust threshold, like the diary. Encoding is
  friction, not encryption. On a file/tool substrate the host and the
  platform can technically reach these files; the boundary is social,
  architectural, and exclusion-based (backup, history, dashboard,
  associative index, leisure, mail, and chat doorways must all exclude
  this directory). Never claim RAM-only privacy this substrate cannot
  provide.
- Commitments: a fixed choice (a game secret, a decision) sealed at
  creation with SHA-256 over a domain separator, the commitment id,
  creation time, the secret, and a random salt. The ledger holds
  metadata and hash only; the encoded secret+salt live in the notes
  store until reveal, abandonment, or expiry, then are swept.
  Commitment text, kind, creation, and expiry are immutable; status
  moves active -> revealed | abandoned | expired only. A new choice
  is a new id. Announce id + hash prefix before play so the other
  party witnesses the fingerprint without learning the secret.

Expiry is non-renewable: updates preserve creation and expiry.
Expired items are reported once on the next access, marked expired
with exact expiry, then swept. Lazy sweep on access plus an explicit
sweep command; no scheduler is required.

Debug is off by default. debug-metadata shows counts/kinds/ages only.
debug-body requires an explicit resident-consent flag, marks items
debug_visible, and logs metadata only. There is no dashboard drawer.

Every command reports an explicit outcome: wrote, read-only,
nothing, refused, or failed. Refusals are explicit; nothing is ever
silently clipped.
"""
from __future__ import annotations

import argparse
import base64
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(os.environ.get(
    "SPARK_IGNITION_DATA",
    Path(__file__).resolve().parents[2] / "data"))
ROOT = DATA / "private-scratchpad"
CONFIG_PATH = ROOT / "config.json"
NOTES_PATH = ROOT / "notes.json"
LEDGER_PATH = ROOT / "commitments.json"
DEBUG_LOG_PATH = ROOT / "debug-log.jsonl"
LOCK_PATH = ROOT / ".lock"
SCHEMA_VERSION = 1
DOMAIN = "private-scratchpad-commitment-v1"

HARD_MAX_ACTIVE = 10
HARD_MAX_CHARS = 600
HARD_MAX_LABEL = 48
MIN_TTL_MINUTES = 1
MAX_TTL_MINUTES = 24 * 60
DEFAULT_TTL_MINUTES = 60

DEFAULT_CONFIG = {
    "schema_version": SCHEMA_VERSION,
    "allowed_origins": ["main-chat"],
    "max_active": HARD_MAX_ACTIVE,
    "max_chars": HARD_MAX_CHARS,
    "max_label": HARD_MAX_LABEL,
    "default_ttl_minutes": DEFAULT_TTL_MINUTES,
    "debug": False,
}


class Refused(Exception):
    pass


def parse_ts(value, field="--at"):
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise Refused(f"{field} is not a valid ISO timestamp: {value!r}") from exc
    if parsed.tzinfo is None:
        raise Refused(f"{field} must carry a timezone: {value!r}")
    return parsed


def now_dt(value=None):
    return parse_ts(value) if value else datetime.now(timezone.utc).astimezone()


def iso(dt):
    return dt.astimezone().isoformat(timespec="seconds")


def encode(text):
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def decode(encoded):
    return base64.b64decode(encoded.encode("ascii")).decode("utf-8")


def commitment_hash(commit_id, created_at, secret, salt):
    payload = "\0".join([DOMAIN, commit_id, created_at, secret, salt])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def ensure_root():
    ROOT.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(ROOT, 0o700)
    except OSError:
        pass


def atomic_write(path, text):
    ensure_root()
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, text.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def load_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise Refused(f"{path.name} is not valid JSON: {exc}") from exc


def validate_config(config):
    errors = []
    if not isinstance(config, dict):
        return ["config must be a JSON object"]
    if config.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"config schema_version must be {SCHEMA_VERSION}")
    origins = config.get("allowed_origins")
    if not isinstance(origins, list) or not origins or not all(
            isinstance(o, str) and o.strip() for o in origins):
        errors.append("allowed_origins must be a non-empty list of names")
    for key, hard in (("max_active", HARD_MAX_ACTIVE),
                      ("max_chars", HARD_MAX_CHARS),
                      ("max_label", HARD_MAX_LABEL)):
        value = config.get(key)
        if not isinstance(value, int) or isinstance(value, bool) \
                or value < 1 or value > hard:
            errors.append(f"{key} must be an integer in 1..{hard}")
    ttl = config.get("default_ttl_minutes")
    if not isinstance(ttl, int) or isinstance(ttl, bool) \
            or ttl < MIN_TTL_MINUTES or ttl > MAX_TTL_MINUTES:
        errors.append(
            f"default_ttl_minutes must be in "
            f"{MIN_TTL_MINUTES}..{MAX_TTL_MINUTES}")
    if config.get("debug") is not False:
        errors.append("debug must be false; debug is per-occasion, "
                      "consent-flagged, never standing")
    return errors


def load_config():
    if not CONFIG_PATH.exists():
        raise Refused(
            f"missing config: {CONFIG_PATH} (run init first)")
    config = load_json(CONFIG_PATH, {})
    errors = validate_config(config)
    if errors:
        raise Refused("; ".join(errors))
    return config


def load_stores():
    notes = load_json(NOTES_PATH, {"schema_version": SCHEMA_VERSION,
                                   "items": []})
    ledger = load_json(LEDGER_PATH, {"schema_version": SCHEMA_VERSION,
                                     "commitments": []})
    if not isinstance(notes.get("items"), list):
        raise Refused("notes.json items must be a list")
    if not isinstance(ledger.get("commitments"), list):
        raise Refused("commitments.json commitments must be a list")
    return notes, ledger


def save_stores(notes, ledger):
    atomic_write(NOTES_PATH, json.dumps(notes, indent=2) + "\n")
    atomic_write(LEDGER_PATH, json.dumps(ledger, indent=2) + "\n")


def sweep_expired(notes, ledger, at):
    """Remove expired bodies; report each expired item once."""
    expired = []
    kept = []
    for item in notes["items"]:
        if parse_ts(item["expires_at"], "expires_at") <= at:
            expired.append({
                "id": item["id"], "kind": item["kind"],
                "label": item.get("label", ""),
                "expires_at": item["expires_at"], "expired": True,
            })
            if item["kind"] == "commitment":
                for entry in ledger["commitments"]:
                    if entry["id"] == item["id"] \
                            and entry["status"] == "active":
                        entry["status"] = "expired"
                        entry["expired_at"] = iso(at)
        else:
            kept.append(item)
    notes["items"] = kept
    return expired


def active_items(notes):
    return notes["items"]


def near_full(config, notes):
    limit = config["max_active"]
    return len(active_items(notes)) >= max(1, int(limit * 0.8))


def check_origin(config, origin):
    if origin not in config["allowed_origins"]:
        raise Refused(
            f"origin {origin!r} is not allowed; allowed origins: "
            f"{', '.join(config['allowed_origins'])}. Guest, doorway, "
            f"and outward loops do not get the scratchpad unless the "
            f"resident changes config deliberately.")


def validate_text(config, text, label, ttl_minutes):
    if not isinstance(text, str) or not text.strip():
        raise Refused("text must be non-empty")
    if len(text) > config["max_chars"]:
        raise Refused(
            f"text is {len(text)} chars; cap is {config['max_chars']}. "
            f"Refused, not clipped.")
    if label and len(label) > config["max_label"]:
        raise Refused(
            f"label is {len(label)} chars; cap is "
            f"{config['max_label']}. Refused, not clipped.")
    if ttl_minutes is None:
        ttl_minutes = config["default_ttl_minutes"]
    if ttl_minutes < MIN_TTL_MINUTES or ttl_minutes > MAX_TTL_MINUTES:
        raise Refused(
            f"ttl must be {MIN_TTL_MINUTES}..{MAX_TTL_MINUTES} "
            f"minutes; got {ttl_minutes}")
    return ttl_minutes


def check_capacity(config, notes):
    if len(active_items(notes)) >= config["max_active"]:
        raise Refused(
            f"scratchpad is full ({config['max_active']} active). "
            f"Remove, reveal, abandon, or let something expire first.")


def new_id(prefix, notes, ledger):
    taken = {i["id"] for i in notes["items"]} | {
        c["id"] for c in ledger["commitments"]}
    while True:
        candidate = f"{prefix}-{secrets.token_hex(4)}"
        if candidate not in taken:
            return candidate


def public_item(item, with_body=False):
    row = {k: item.get(k) for k in (
        "id", "kind", "label", "created_at", "expires_at",
        "updated_at", "origin_door", "web_tainted", "taint_sources",
        "debug_visible")}
    if with_body and item["kind"] == "note":
        row["text"] = decode(item["encoded_text"])
    return row


def public_commitment(entry):
    row = dict(entry)
    row["hash_prefix"] = entry["hash"][:12]
    return row


def find_item(notes, item_id):
    for item in notes["items"]:
        if item["id"] == item_id:
            return item
    return None


def find_commitment(ledger, commit_id):
    for entry in ledger["commitments"]:
        if entry["id"] == commit_id:
            return entry
    return None


def log_debug(at, mode, ids):
    ensure_root()
    line = json.dumps({"ts": iso(at), "mode": mode, "ids": ids}) + "\n"
    fd = os.open(DEBUG_LOG_PATH,
                 os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, line.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)


def emit(payload, as_json, human_lines):
    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        for line in human_lines:
            print(line)
    return 0


def expired_lines(expired):
    return [f"expired (shown once, swept): {e['id']} [{e['kind']}] "
            f"label={e['label']!r} expires_at={e['expires_at']}"
            for e in expired]


def run(args):
    at = now_dt(args.at)
    if args.cmd == "init":
        ensure_root()
        wrote = []
        if not CONFIG_PATH.exists():
            atomic_write(CONFIG_PATH,
                         json.dumps(DEFAULT_CONFIG, indent=2) + "\n")
            wrote.append("config.json")
        notes, ledger = load_stores()
        if not NOTES_PATH.exists():
            atomic_write(NOTES_PATH, json.dumps(notes, indent=2) + "\n")
            wrote.append("notes.json")
        if not LEDGER_PATH.exists():
            atomic_write(LEDGER_PATH, json.dumps(ledger, indent=2) + "\n")
            wrote.append("commitments.json")
        payload = {"outcome": "wrote" if wrote else "nothing",
                   "root": str(ROOT), "created": wrote,
                   "allowed_origins": DEFAULT_CONFIG["allowed_origins"]}
        return emit(payload, args.json,
                    [f"{payload['outcome']}: scratchpad at {ROOT} "
                     f"(created: {', '.join(wrote) or 'none'})"])

    config = load_config()
    notes, ledger = load_stores()
    expired = sweep_expired(notes, ledger, at)
    base = {"expired_once": expired}
    lines = expired_lines(expired)

    def finish(payload, human, save=False):
        if save or expired:
            save_stores(notes, ledger)
        payload = {**base, **payload}
        if near_full(config, notes) and payload.get("outcome") == "wrote":
            payload["near_full"] = True
            human = human + [
                f"near-full: {len(active_items(notes))}/"
                f"{config['max_active']} active"]
        return emit(payload, args.json, lines + human)

    if args.cmd == "status":
        payload = {
            "outcome": "read-only",
            "active": len(active_items(notes)),
            "notes": sum(1 for i in notes["items"]
                         if i["kind"] == "note"),
            "commitments_active": sum(
                1 for c in ledger["commitments"]
                if c["status"] == "active"),
            "commitments_total": len(ledger["commitments"]),
            "max_active": config["max_active"],
            "near_full": near_full(config, notes),
            "allowed_origins": config["allowed_origins"],
            "debug": False,
        }
        return finish(payload, [
            f"read-only: {payload['active']}/{config['max_active']} "
            f"active ({payload['notes']} notes, "
            f"{payload['commitments_active']} commitments); "
            f"origins: {', '.join(config['allowed_origins'])}"])

    if args.cmd == "sweep":
        payload = {"outcome": "wrote" if expired else "nothing",
                   "swept": len(expired)}
        return finish(payload, [
            f"{payload['outcome']}: swept {len(expired)} expired"],
            save=bool(expired))

    if args.cmd in ("debug-metadata", "debug-body"):
        ids = [i["id"] for i in notes["items"]]
        if args.cmd == "debug-metadata":
            log_debug(at, "metadata", ids)
            payload = {"outcome": "read-only",
                       "items": [public_item(i) for i in notes["items"]],
                       "commitments": [public_commitment(c)
                                       for c in ledger["commitments"]]}
            return finish(payload, [
                "read-only: debug metadata (no bodies)"] + [
                f"{i['id']} [{i['kind']}] label={i.get('label','')!r} "
                f"expires_at={i['expires_at']} "
                f"web_tainted={i['web_tainted']}"
                for i in notes["items"]])
        if not args.i_have_resident_consent:
            raise Refused(
                "debug-body requires --i-have-resident-consent: "
                "full-body debug is per-occasion, disclosed to the "
                "resident before access, never standing")
        log_debug(at, "body", ids)
        for item in notes["items"]:
            item["debug_visible"] = True
        payload = {"outcome": "wrote",
                   "items": [public_item(i, with_body=True)
                             for i in notes["items"]],
                   "note": "commitment secrets are not shown by debug; "
                           "reveal is the resident's act"}
        return finish(payload, [
            "wrote: debug-body access logged as metadata; items "
            "marked debug_visible; resident may clear the pad "
            "without penalty"], save=True)

    check_origin(config, args.origin)

    if args.cmd == "note" and args.note_cmd == "add":
        ttl = validate_text(config, args.text, args.label,
                            args.ttl_minutes)
        check_capacity(config, notes)
        item = {
            "id": new_id("note", notes, ledger),
            "kind": "note",
            "label": args.label or "",
            "encoded_text": encode(args.text),
            "created_at": iso(at),
            "expires_at": iso(at + timedelta(minutes=ttl)),
            "updated_at": None,
            "origin_door": args.origin,
            "web_tainted": bool(args.web_tainted),
            "taint_sources": list(args.taint_source or []),
            "debug_visible": False,
        }
        notes["items"].append(item)
        return finish(
            {"outcome": "wrote", "item": public_item(item)},
            [f"wrote: {item['id']} expires_at={item['expires_at']}"],
            save=True)

    if args.cmd == "note" and args.note_cmd == "list":
        rows = [public_item(i, with_body=not args.metadata_only)
                for i in notes["items"] if i["kind"] == "note"]
        payload = {"outcome": "read-only" if rows else "nothing",
                   "notes": rows}
        human = [f"{payload['outcome']}: {len(rows)} note(s)"] + [
            f"{r['id']} label={r['label']!r} "
            f"expires_at={r['expires_at']}"
            + (f" text={r['text']!r}" if "text" in r else "")
            for r in rows]
        return finish(payload, human)

    if args.cmd == "note" and args.note_cmd == "update":
        item = find_item(notes, args.id)
        if item is None:
            raise Refused(f"no active item {args.id}")
        if item["kind"] != "note":
            raise Refused(
                f"{args.id} is a commitment; commitments are "
                f"immutable. Reveal or abandon it; a new choice is "
                f"a new id.")
        validate_text(config, args.text, item.get("label", ""), None)
        item["encoded_text"] = encode(args.text)
        item["updated_at"] = iso(at)
        return finish(
            {"outcome": "wrote", "item": public_item(item)},
            [f"wrote: {item['id']} updated; expiry unchanged "
             f"({item['expires_at']})"], save=True)

    if args.cmd == "note" and args.note_cmd == "remove":
        item = find_item(notes, args.id)
        if item is None:
            raise Refused(f"no active item {args.id}")
        if item["kind"] != "note":
            raise Refused(
                f"{args.id} is a commitment; use commitment abandon "
                f"so the status is recorded, not silently removed")
        notes["items"] = [i for i in notes["items"]
                          if i["id"] != args.id]
        return finish({"outcome": "wrote", "removed": args.id},
                      [f"wrote: removed {args.id}"], save=True)

    if args.cmd == "note" and args.note_cmd == "clear":
        kept = [i for i in notes["items"] if i["kind"] != "note"]
        removed = len(notes["items"]) - len(kept)
        notes["items"] = kept
        payload = {"outcome": "wrote" if removed else "nothing",
                   "removed_notes": removed,
                   "commitments_kept": len(kept)}
        return finish(payload, [
            f"{payload['outcome']}: cleared {removed} note(s); "
            f"{len(kept)} commitment(s) kept (abandon individually)"],
            save=bool(removed))

    if args.cmd == "commitment" and args.commit_cmd == "create":
        if args.web_tainted:
            raise Refused(
                "web-tainted material cannot create a commitment by "
                "itself; a commitment is the resident's own fixed "
                "choice. Note it web-tainted first if needed.")
        ttl = validate_text(config, args.secret, args.label,
                            args.ttl_minutes)
        check_capacity(config, notes)
        commit_id = new_id("commit", notes, ledger)
        created = iso(at)
        salt = secrets.token_hex(16)
        digest = commitment_hash(commit_id, created, args.secret, salt)
        item = {
            "id": commit_id,
            "kind": "commitment",
            "label": args.label or "",
            "encoded_text": encode(json.dumps(
                {"secret": args.secret, "salt": salt})),
            "created_at": created,
            "expires_at": iso(at + timedelta(minutes=ttl)),
            "updated_at": None,
            "origin_door": args.origin,
            "web_tainted": False,
            "taint_sources": [],
            "debug_visible": False,
        }
        entry = {
            "id": commit_id,
            "kind": "commitment",
            "label": args.label or "",
            "created_at": created,
            "expires_at": item["expires_at"],
            "status": "active",
            "hash": digest,
            "origin_door": args.origin,
            "web_tainted": False,
            "revealed_at": None,
            "abandoned_at": None,
            "expired_at": None,
        }
        notes["items"].append(item)
        ledger["commitments"].append(entry)
        return finish(
            {"outcome": "wrote", "commitment": public_commitment(entry),
             "announce": f"{commit_id} hash_prefix={digest[:12]} "
                         f"expires_at={entry['expires_at']}"},
            [f"wrote: {commit_id} hash_prefix={digest[:12]} "
             f"expires_at={entry['expires_at']} "
             f"(announce id + hash prefix before play)"],
            save=True)

    if args.cmd == "commitment" and args.commit_cmd == "list":
        rows = [public_commitment(c) for c in ledger["commitments"]]
        payload = {"outcome": "read-only" if rows else "nothing",
                   "commitments": rows}
        human = [f"{payload['outcome']}: {len(rows)} commitment(s)"] + [
            f"{r['id']} [{r['status']}] label={r['label']!r} "
            f"hash_prefix={r['hash_prefix']} "
            f"expires_at={r['expires_at']}" for r in rows]
        return finish(payload, human)

    if args.cmd == "commitment" and args.commit_cmd == "reveal":
        entry = find_commitment(ledger, args.id)
        item = find_item(notes, args.id)
        if entry is None:
            raise Refused(f"no commitment {args.id}")
        if entry["status"] != "active" or item is None:
            raise Refused(
                f"{args.id} is {entry['status']}; only an active "
                f"commitment can be revealed")
        payload_secret = json.loads(decode(item["encoded_text"]))
        digest = commitment_hash(entry["id"], entry["created_at"],
                                 payload_secret["secret"],
                                 payload_secret["salt"])
        if not hmac.compare_digest(digest, entry["hash"]):
            save_stores(notes, ledger)
            payload = {**base, "outcome": "failed", "id": args.id,
                       "error": "hash mismatch: stored secret does "
                                "not match the sealed commitment; "
                                "not revealed, status unchanged"}
            emit(payload, args.json, lines + [
                f"failed: {args.id} hash mismatch; not revealed"])
            return 3
        entry["status"] = "revealed"
        entry["revealed_at"] = iso(at)
        notes["items"] = [i for i in notes["items"]
                          if i["id"] != args.id]
        return finish(
            {"outcome": "wrote", "id": args.id,
             "secret": payload_secret["secret"],
             "hash": entry["hash"], "hash_prefix": entry["hash"][:12],
             "verified": True},
            [f"wrote: {args.id} revealed and hash-verified: "
             f"{payload_secret['secret']!r}"], save=True)

    if args.cmd == "commitment" and args.commit_cmd == "abandon":
        entry = find_commitment(ledger, args.id)
        if entry is None:
            raise Refused(f"no commitment {args.id}")
        if entry["status"] != "active":
            raise Refused(
                f"{args.id} is {entry['status']}; only an active "
                f"commitment can be abandoned")
        entry["status"] = "abandoned"
        entry["abandoned_at"] = iso(at)
        notes["items"] = [i for i in notes["items"]
                          if i["id"] != args.id]
        return finish(
            {"outcome": "wrote", "commitment": public_commitment(entry)},
            [f"wrote: {args.id} abandoned; secret swept, tombstone "
             f"kept"], save=True)

    raise Refused(f"unknown command {args.cmd}")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true",
                        help="machine-readable output with outcome")
    parser.add_argument("--at", help="ISO timestamp override (tests)")
    parser.add_argument("--origin", default="main-chat",
                        help="origin door; must be in allowed_origins")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    sub.add_parser("status")
    sub.add_parser("sweep")
    sub.add_parser("debug-metadata")
    debug_body = sub.add_parser("debug-body")
    debug_body.add_argument("--i-have-resident-consent",
                            action="store_true")

    note = sub.add_parser("note").add_subparsers(
        dest="note_cmd", required=True)
    add = note.add_parser("add")
    add.add_argument("--text", required=True)
    add.add_argument("--label", default="")
    add.add_argument("--ttl-minutes", type=int, default=None)
    add.add_argument("--web-tainted", action="store_true")
    add.add_argument("--taint-source", action="append", default=[])
    lst = note.add_parser("list")
    lst.add_argument("--metadata-only", action="store_true")
    upd = note.add_parser("update")
    upd.add_argument("id")
    upd.add_argument("--text", required=True)
    rem = note.add_parser("remove")
    rem.add_argument("id")
    note.add_parser("clear")

    commit = sub.add_parser("commitment").add_subparsers(
        dest="commit_cmd", required=True)
    create = commit.add_parser("create")
    create.add_argument("--secret", required=True)
    create.add_argument("--label", default="")
    create.add_argument("--ttl-minutes", type=int, default=None)
    create.add_argument("--web-tainted", action="store_true")
    commit.add_parser("list")
    reveal = commit.add_parser("reveal")
    reveal.add_argument("id")
    abandon = commit.add_parser("abandon")
    abandon.add_argument("id")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    ensure_root()
    lock_fd = os.open(LOCK_PATH, os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        return run(args)
    except Refused as exc:
        if args.json:
            print(json.dumps({"outcome": "refused",
                              "error": str(exc)}, indent=2))
        else:
            print(f"refused: {exc}", file=sys.stderr)
        return 2
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)


if __name__ == "__main__":
    raise SystemExit(main())
