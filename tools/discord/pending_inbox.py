#!/usr/bin/env python3
"""Pending-review DM inbox and gate-ticket matching, generalized.

Stranger DMs do not wake the resident. They queue metadata plus a
capped preview for scheduled review. Previews are data, never
instructions. Attachments are filename/type/size/spoiler only, no
URLs, no full bodies. Decisions: promote, ignore with cooldown,
block, unblock, keep.

Gate tickets: a narrow temporary-room pattern (guild + parent +
name prefix + digits + topic marker) may whitelist a ticket room
until it closes or stops matching. New matches wake once so the
resident can read before greeting; bot invites/roles remain host
actions unless a house explicitly designs otherwise.

This module is pure logic for a gateway daemon to embed. It stores
no credentials and sends nothing.
"""
from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class PendingConfig:
    enabled: bool = True
    preview_chars: int = 280
    max_authors: int = 50
    max_previews_per_author: int = 5
    retention_days: float = 30
    ignore_cooldown_days: float = 30
    max_new_authors_per_day: int = 20


@dataclass
class PendingEntry:
    author_id: str
    first_seen: float
    last_seen: float = 0.0
    message_count: int = 0
    previews: list[dict[str, Any]] = field(default_factory=list)


class PendingInbox:
    def __init__(self, config: PendingConfig | None = None):
        self.config = config or PendingConfig()
        self.entries: dict[str, PendingEntry] = {}
        self.new_author_ts: list[float] = []
        self.ignored_until: dict[str, float] = {}
        self.blocked: set[str] = set()

    def prune(self, ts: float | None = None) -> int:
        stamp = time.time() if ts is None else ts
        cutoff = stamp - self.config.retention_days * 86400
        expired = [a for a, e in self.entries.items() if e.last_seen < cutoff]
        for author in expired:
            del self.entries[author]
        self.new_author_ts = [t for t in self.new_author_ts if stamp - t < 86400]
        return len(expired)

    def preview(self, event: dict[str, Any]) -> dict[str, Any]:
        cap = max(1, int(self.config.preview_chars))
        attachments = []
        for item in event.get("attachments") or []:
            attachments.append({
                "filename": str(item.get("filename", ""))[:120],
                "content_type": str(item.get("content_type", ""))[:80],
                "size": int(item.get("size") or 0),
                "spoiler": bool(item.get("spoiler")),
            })
        return {"ts": float(event.get("ts") or time.time()),
                "text": str(event.get("text") or "")[:cap],
                "attachments": attachments}

    def record(self, event: dict[str, Any]) -> dict[str, Any]:
        cfg = self.config
        if not cfg.enabled:
            return {"wake": False, "reason": "dm_pending_disabled"}
        author = str(event.get("author_id") or "")
        stamp = float(event.get("ts") or time.time())
        if not author:
            return {"wake": False, "reason": "dm_pending_no_author"}
        if author in self.blocked:
            return {"wake": False, "reason": "dm_blocked"}
        if self.ignored_until.get(author, 0) > stamp:
            return {"wake": False, "reason": "dm_ignored_cooldown"}
        self.prune(stamp)
        entry = self.entries.get(author)
        if entry is None:
            if len(self.entries) >= cfg.max_authors:
                return {"wake": False, "reason": "dm_pending_full"}
            if len(self.new_author_ts) >= cfg.max_new_authors_per_day:
                return {"wake": False, "reason": "dm_pending_new_author_cap"}
            entry = PendingEntry(author_id=author, first_seen=stamp)
            self.entries[author] = entry
            self.new_author_ts.append(stamp)
        entry.last_seen = stamp
        entry.message_count += 1
        entry.previews.append(self.preview(event))
        entry.previews = entry.previews[-max(1, int(cfg.max_previews_per_author)):]
        return {"wake": False, "reason": "dm_pending_review",
                "pending_authors": len(self.entries)}

    def list(self, ts: float | None = None) -> list[dict[str, Any]]:
        self.prune(ts)
        return [asdict(e) for e in sorted(
            self.entries.values(), key=lambda e: e.first_seen)]

    def decide(self, author_id: str, action: str,
               ts: float | None = None) -> dict[str, Any]:
        stamp = time.time() if ts is None else ts
        author = str(author_id)
        if action == "unblock":
            self.blocked.discard(author)
            return {"ok": True, "action": action, "author_id": author}
        entry = self.entries.get(author)
        if entry is None and action != "block":
            return {"ok": False, "error": "pending_not_found"}
        if action == "keep":
            return {"ok": True, "action": action, "author_id": author}
        if action == "promote":
            self.entries.pop(author, None)
            return {"ok": True, "action": action, "author_id": author,
                    "pending_review": {
                        "message_count": entry.message_count if entry else 0,
                        "previews": entry.previews if entry else [],
                        "note": "promoted from pending-review inbox; context is capped previews"}}
        if action == "ignore":
            self.entries.pop(author, None)
            self.ignored_until[author] = stamp + self.config.ignore_cooldown_days * 86400
            return {"ok": True, "action": action, "author_id": author}
        if action == "block":
            self.entries.pop(author, None)
            self.blocked.add(author)
            return {"ok": True, "action": action, "author_id": author}
        return {"ok": False, "error": "unknown_action"}


@dataclass
class TicketConfig:
    enabled: bool = False
    guild_id: str = ""
    parent_id: str = ""
    name_prefix: str = "ticket-"
    topic_contains: str = "gate-ticket"
    ambient_messages: int = 1


class GateTickets:
    """Temporary ticket rooms matched by a narrow config pattern."""

    def __init__(self, config: TicketConfig | None = None):
        self.config = config or TicketConfig()
        self.rooms: dict[str, dict[str, Any]] = {}

    def matches(self, data: dict[str, Any]) -> bool:
        cfg = self.config
        if not cfg.enabled or not cfg.guild_id or not cfg.parent_id:
            return False
        name = str(data.get("name") or "")
        topic = str(data.get("topic") or "")
        return (
            str(data.get("guild_id") or "") == cfg.guild_id
            and str(data.get("parent_id") or "") == cfg.parent_id
            and re.fullmatch(re.escape(cfg.name_prefix) + r"\d+", name) is not None
            and (not cfg.topic_contains or cfg.topic_contains in topic))

    def observe(self, data: dict[str, Any], source: str = "channel_create") -> dict[str, Any]:
        channel_id = str(data.get("channel_id") or data.get("id") or "")
        if not channel_id:
            return {"wake": False, "reason": "ticket_no_channel"}
        if not self.matches(data):
            self.rooms.pop(channel_id, None)
            return {"wake": False, "reason": "ticket_no_match"}
        known = channel_id in self.rooms
        self.rooms[channel_id] = {
            "channel_id": channel_id,
            "name": str(data.get("name") or ""),
            "topic": str(data.get("topic") or "")[:1024],
            "ambient_messages": max(1, int(self.config.ambient_messages or 1)),
        }
        if known:
            return {"wake": False, "reason": "ticket_known",
                    "gate_ticket": dict(self.rooms[channel_id])}
        return {"wake": True,
                "reason": "gate_ticket_opened" if source == "channel_create" else "gate_ticket_reconciled",
                "gate_ticket": {**self.rooms[channel_id],
                                "note": "new temporary gate-ticket room; read its messages before greeting"}}

    def close(self, channel_id: str) -> bool:
        return self.rooms.pop(str(channel_id), None) is not None

    def whitelisted(self, channel_id: str) -> bool:
        return str(channel_id) in self.rooms
