#!/usr/bin/env python3
"""Discord DM transcript backup.

Scope: DMs ONLY, a standing house ruling. Public/guild channels are
excluded (saving everything gets messy fast and involves people who did not
sign up for a house archive), and the stranger pending-DM pen is excluded.

DM channel IDs are discovered from the doorway conversation log
(data/discord/conversation-log.jsonl, entries with "is_dm": true).
Message history is fetched read-only via a Discord helper CLI
(SPARK_IGNITION_DISCORD_HELPER, a command that answers
`messages CHANNEL_ID --limit/--after/--before` with JSON).

Output mirrors the chat transcript backup conventions
(docs/transcripts.md):
  - append-only JSONL, one file per channel, under
    data/transcripts/discord-dms/<channel_id>.jsonl
  - one object per message: channel_id, message_id, timestamp,
    author_id, author_name, text, attachments[]
  - attachments recorded as filename/content_type/size ONLY, never URLs
  - one-time codes and credentials are redacted (see redact() below; the
    chat backup is an agent routine with no shared helper, so this is a
    conservative equivalent, documented here)
  - watermarks in discord-dms/state.json (channel_id -> newest
    message_id/timestamp backed up); a re-run with nothing new appends
    nothing
  - private residue: never share/index/dashboard/surface contents; used
    only to recover context or correct over-recording, never pretended
    into memory

The summary printed at the end contains counts and metadata only; message
content is never printed.

Usage: discord_transcript_backup.py [--limit-per-page N]
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

DATA = Path(os.environ.get(
    "SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
HELPER = os.environ.get("SPARK_IGNITION_DISCORD_HELPER", "")
CONVERSATION_LOG = DATA / "discord" / "conversation-log.jsonl"
OUT_DIR = DATA / "transcripts" / "discord-dms"
STATE_FILE = OUT_DIR / "state.json"

# --- Redaction (conservative equivalent of the chat backup's rule) --------
# Applied to message text before it is written. Patterns target things that
# look like one-time codes or credentials, not ordinary prose:
#   - Discord bot/user token shape (three dotted segments)
#   - JWTs (eyJ...)
#   - key:value / key=value pairs where the key names a credential
#   - long hex or base64-ish runs (>= 32 chars) that read as tokens/keys
#   - 6-digit codes appearing near a code-ish word (code, otp, verification,
#     codigo, senha) within a short window
REDACTIONS = [
    (re.compile(r"[\w-]{23,28}\.[\w-]{6}\.[\w-]{27,}"), "[redacted-token]"),
    (re.compile(r"eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}"), "[redacted-token]"),
    (
        re.compile(
            r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|bearer)\b(\s*[:=]\s*)\S+"
        ),
        r"\1\2[redacted]",
    ),
    (re.compile(r"\b[0-9a-fA-F]{32,}\b"), "[redacted-token]"),
    (re.compile(r"\b[A-Za-z0-9+/=_-]{40,}\b"), "[redacted-token]"),
    (
        re.compile(
            r"(?i)\b(code|codigo|código|otp|verification|verify|senha)\b([^0-9]{0,30})\b\d{6}\b"
        ),
        r"\1\2[redacted-code]",
    ),
    (
        re.compile(
            r"(?i)\b\d{6}\b([^0-9]{0,30})\b(code|codigo|código|otp|verification|verify)\b"
        ),
        r"[redacted-code]\1\2",
    ),
]


def redact(text: str) -> str:
    if not text:
        return text
    for pattern, repl in REDACTIONS:
        text = pattern.sub(repl, text)
    return text


# --- Discovery -------------------------------------------------------------

def discover_dm_channels() -> list[str]:
    ids = set()
    with CONVERSATION_LOG.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if entry.get("is_dm") is True and entry.get("channel_id"):
                ids.add(str(entry["channel_id"]))
    return sorted(ids)


# --- Fetching ---------------------------------------------------------------

class FetchError(Exception):
    pass


def fetch_page(channel_id: str, limit: int, after: str | None = None,
               before: str | None = None) -> list[dict]:
    cmd = shlex.split(HELPER) + ["messages", channel_id, "--limit", str(limit)]
    if after:
        cmd += ["--after", after]
    if before:
        cmd += ["--before", before]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired as exc:
        raise FetchError(f"timeout fetching channel {channel_id}") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        tail = detail[-1][:200] if detail else "no output"
        raise FetchError(f"helper exited {proc.returncode} for channel {channel_id}: {tail}")
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise FetchError(f"non-JSON output for channel {channel_id}") from exc
    if isinstance(data, dict):
        data = data.get("messages", [])
    if not isinstance(data, list):
        raise FetchError(f"unexpected payload shape for channel {channel_id}")
    return data


def fetch_all_backwards(channel_id: str, page: int) -> list[dict]:
    """First seed: page backwards with --before until history is exhausted."""
    collected: dict[int, dict] = {}
    before = None
    while True:
        batch = fetch_page(channel_id, page, before=before)
        if not batch:
            break
        for msg in batch:
            collected[int(msg["id"])] = msg
        oldest = min(int(m["id"]) for m in batch)
        if len(batch) < page:
            break
        before = str(oldest)
        time.sleep(0.3)
    return [collected[k] for k in sorted(collected)]


def fetch_new_forwards(channel_id: str, watermark_id: int, page: int) -> list[dict]:
    """Incremental: page forwards with --after the watermark."""
    collected: dict[int, dict] = {}
    after = watermark_id
    while True:
        batch = fetch_page(channel_id, page, after=str(after))
        fresh = [m for m in batch if int(m["id"]) > watermark_id]
        if not fresh:
            break
        for msg in fresh:
            collected[int(msg["id"])] = msg
        after = max(int(m["id"]) for m in fresh)
        if len(batch) < page:
            break
        time.sleep(0.3)
    return [collected[k] for k in sorted(collected)]


# --- Records -----------------------------------------------------------------

def to_record(channel_id: str, msg: dict) -> dict:
    author = msg.get("author") or {}
    attachments = []
    for att in msg.get("attachments") or []:
        if not isinstance(att, dict):
            continue
        attachments.append({
            "filename": att.get("filename"),
            "content_type": att.get("content_type"),
            "size": att.get("size"),
        })
    return {
        "channel_id": str(msg.get("channel_id") or channel_id),
        "message_id": str(msg["id"]),
        "timestamp": msg.get("timestamp"),
        "author_id": str(author.get("id")) if author.get("id") else None,
        "author_name": author.get("username") or author.get("global_name"),
        "text": redact(msg.get("content") or ""),
        "attachments": attachments,
    }


def count_lines(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open(encoding="utf-8") as fh:
        return sum(1 for line in fh if line.strip())


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def save_state(state: dict) -> None:
    tmp = STATE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(STATE_FILE)


# --- Main ----------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Back up Discord DM transcripts (DMs only).")
    parser.add_argument("--limit-per-page", type=int, default=100,
                        help="messages per helper fetch (default 100)")
    args = parser.parse_args()
    if not HELPER:
        print("SPARK_IGNITION_DISCORD_HELPER is not set: point it at a Discord "
              "helper CLI that answers `messages CHANNEL_ID --limit N` "
              "with JSON.", file=sys.stderr)
        return 2
    page = max(1, min(args.limit_per_page, 100))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    channels = discover_dm_channels()
    state = load_state()

    print(f"Discovered {len(channels)} DM channel(s) in the conversation log.")
    failures = []
    grand_appended = 0

    for channel_id in channels:
        path = OUT_DIR / f"{channel_id}.jsonl"
        entry = state.get(channel_id) or {}
        watermark = entry.get("newest_message_id")

        # If the file exists but state was lost, rebuild the watermark from
        # the file's last line rather than re-appending history.
        if watermark is None and path.exists() and count_lines(path) > 0:
            with path.open(encoding="utf-8") as fh:
                last = None
                for line in fh:
                    if line.strip():
                        last = line
            if last:
                watermark = json.loads(last)["message_id"]

        try:
            if watermark is None:
                messages = fetch_all_backwards(channel_id, page)
            else:
                messages = fetch_new_forwards(channel_id, int(watermark), page)
        except FetchError as exc:
            failures.append(str(exc))
            print(f"channel {channel_id}: FAILED ({exc}); skipped, will retry next run")
            continue

        records = [to_record(channel_id, m) for m in messages]
        if records:
            with path.open("a", encoding="utf-8") as fh:
                for rec in records:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            newest = records[-1]
            state[channel_id] = {
                "file": f"discord-dms/{channel_id}.jsonl",
                "newest_message_id": newest["message_id"],
                "newest_timestamp": newest["timestamp"],
                "messages": count_lines(path),
            }
        else:
            state.setdefault(channel_id, {
                "file": f"discord-dms/{channel_id}.jsonl",
                "newest_message_id": watermark,
                "newest_timestamp": entry.get("newest_timestamp"),
                "messages": count_lines(path),
            })
            state[channel_id]["messages"] = count_lines(path)

        total = count_lines(path)
        grand_appended += len(records)
        mode = "seed" if watermark is None else "incremental"
        print(f"channel {channel_id} ({mode}): appended {len(records)}, total lines {total}")

    save_state(state)
    total_lines = sum(count_lines(OUT_DIR / f"{c}.jsonl") for c in channels)
    print(f"Done. Appended {grand_appended} message(s) across {len(channels)} channel(s); "
          f"{total_lines} total lines on disk.")
    if failures:
        print(f"{len(failures)} channel(s) failed and were skipped (see above).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
