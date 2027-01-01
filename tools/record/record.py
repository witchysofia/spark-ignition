#!/usr/bin/env python3
"""The Record: pointer-first house memory for a resident.

A record is an index card, not the memory: a one-line gist, a why,
pointers to where the real account lives, and a walk rule saying when
the gist alone is not enough. See DESIGN.md beside this tool.

Usage:
  record.py add --kind KIND --gist "..." --why "..."
                --pointer ADDR [--pointer ADDR ...]
                --walk recount|decide|quote|none
                [--supersedes rec-XXX]
  record.py get <id>            Show one record (counts as a touch)
  record.py list [--kind KIND]  List records, newest last
  record.py search TERM...      Search gist+why (hits count as touches)
  record.py walk <id> [--via walk|hot]
                                Resolve the record's pointers and print
                                the material behind them
  record.py verify              Re-resolve every pointer; broken ones
                                are reported loudly; updates nothing
  record.py candidate-add ...   Same fields as add, plus --source;
                                lands in the candidate queue only
  record.py candidate-list      Show pending candidates
  record.py candidate-accept <cid>
                                Convert a candidate into a real record
  record.py hot                 Show hot-index scores
  record.py render-hot          Write hot-preview.md (title+addr+rule)
  record.py validate            Schema, id uniqueness, supersede sanity
  record.py tag <id> --person SLUG [--doorway-safe]
                                Append a person tag to record_tags.jsonl
                                (overlay; the store itself never mutates)
  record.py doorway <slug>      Print the doorway card for a person:
                                only their doorway-safe records in full,
                                the rest as a withheld count

Store: records.jsonl (append-only) in the record data dir
(SPARK_IGNITION_DATA/record, or RECORD_DIR when set).
People live in people.json (slug -> {name, handles}); person tags live
in the append-only overlay record_tags.jsonl, merged on read.
Pointer targets can be redirected with RECORD_TRANSCRIPTS_DIR,
RECORD_GALLERY_DIR, RECORD_LIBRARY_TOOL. Timezone comes from
SPARK_IGNITION_TZ (default UTC).
"""

import json
import math
import os
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("SPARK_IGNITION_DATA", REPO / "data"))
TZ = ZoneInfo(os.environ.get("SPARK_IGNITION_TZ", "UTC"))
RECORD_DIR = Path(os.environ.get("RECORD_DIR", DATA / "record"))
RECORDS = RECORD_DIR / "records.jsonl"
CANDIDATES = RECORD_DIR / "candidates.jsonl"
ACCESS = RECORD_DIR / "access.jsonl"
PEOPLE = RECORD_DIR / "people.json"
TAGS = RECORD_DIR / "record_tags.jsonl"
HOT_PREVIEW = RECORD_DIR / "hot-preview.md"
TRANSCRIPTS = Path(os.environ.get(
    "RECORD_TRANSCRIPTS_DIR", DATA / "transcripts" / "chats"))
GALLERY = Path(os.environ.get(
    "RECORD_GALLERY_DIR",
    DATA / "leisure" / "storage" / "ink-and-fang" / "items"))
LIBRARY_TOOL = Path(os.environ.get(
    "RECORD_LIBRARY_TOOL", REPO / "tools" / "library" / "library.py"))

KINDS = {"fact", "episode", "commitment", "correction"}
WALK_RULES = {"recount", "decide", "quote", "none"}
HOT_LIMIT = 12
HALF_LIFE_DAYS = 14.0
GRACE_DAYS = 4
TOUCH_WEIGHTS = {"walk": 1.0, "get": 1.0, "search": 0.5, "hot": 0.25}

DATE_RE = r"\d{4}-\d{2}-\d{2}"
POINTER_PATTERNS = {
    "chat": re.compile(rf'^chat:([a-z0-9][a-z0-9-]*)\s+({DATE_RE})(?:\s+~"([^"]+)")?$'),
    "file": re.compile(r"^file:(\S+?)(?:#(.+))?$"),
    "lib": re.compile(r"^lib:([A-Za-z]+-\d+)$"),
    "gallery": re.compile(r"^gallery:([\w][\w.-]*)$"),
    "discord": re.compile(rf"^discord:(\S+)\s+({DATE_RE})$"),
    "url": re.compile(r"^url:(https?://\S+)$"),
}


def now_iso():
    return datetime.now(TZ).isoformat(timespec="seconds")


def today():
    return datetime.now(TZ).strftime("%Y-%m-%d")


def valid_date(s):
    try:
        datetime.strptime(s, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def parse_pointer(addr):
    """Return (kind, groups) or None if the address is malformed."""
    if not isinstance(addr, str) or ":" not in addr:
        return None
    kind = addr.split(":", 1)[0]
    pattern = POINTER_PATTERNS.get(kind)
    if not pattern:
        return None
    m = pattern.match(addr.strip())
    if not m:
        return None
    if kind in ("chat", "discord") and not valid_date(m.group(2)):
        return None
    return kind, m.groups()


def pointer_ok(addr):
    return parse_pointer(addr) is not None


# ---------- store ----------

def read_jsonl(path):
    rows = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def append_jsonl(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_records():
    return read_jsonl(RECORDS)


def load_people():
    """People registry: slug -> {name, handles}. Empty if not written yet."""
    if not PEOPLE.exists():
        return {}
    try:
        data = json.loads(PEOPLE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def load_tags():
    """Latest tag per record id from the append-only overlay.

    Later lines for the same id override earlier ones, so a tag is
    corrected by appending, never by editing record_tags.jsonl.
    """
    latest = {}
    for row in read_jsonl(TAGS):
        rid = row.get("id")
        if rid:
            latest[rid] = row
    return latest


def load_view():
    """Materialized view: latest state per id, with derived status."""
    records = load_records()
    superseded_by = {}
    for rec in records:
        if rec.get("supersedes"):
            superseded_by[rec["supersedes"]] = rec["id"]
    tags = load_tags()
    for rec in records:
        rec["_effective_status"] = (
            "superseded" if rec["id"] in superseded_by else rec.get("status", "active"))
        rec["_superseded_by"] = superseded_by.get(rec["id"])
        tag = tags.get(rec["id"])
        rec["person"] = tag.get("person") if tag else None
        rec["doorway_safe"] = bool(tag.get("doorway_safe")) if tag else False
    return records


def find_record(records, rid):
    for rec in records:
        if rec["id"] == rid:
            return rec
    return None


def next_record_id(records):
    n = 0
    for rec in records:
        m = re.fullmatch(r"rec-(\d+)", rec.get("id", ""))
        if m:
            n = max(n, int(m.group(1)))
    return f"rec-{n + 1:03d}"


def touch(rid, via):
    if via not in TOUCH_WEIGHTS:
        via = "walk"
    append_jsonl(ACCESS, {"id": rid, "ts": now_iso(), "via": via})


# ---------- pointer resolution ----------

def expand(path_str):
    return Path(os.path.expanduser(path_str))


def resolve_file(groups):
    path = expand(groups[0])
    heading = groups[1] if len(groups) > 1 else None
    if not path.exists():
        return False, f"file not found: {path}"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if heading:
        needle = heading.strip().lower()
        for i, line in enumerate(lines):
            if line.lstrip().startswith("#") and needle in line.lower():
                excerpt = lines[i:i + 40]
                return True, "\n".join(excerpt)
        return False, f"heading not found in {path}: {heading!r}"
    return True, "\n".join(lines[:40])


def resolve_chat(groups):
    slug, day = groups[0], groups[1]
    phrase = groups[2] if len(groups) > 2 else None
    path = TRANSCRIPTS / f"{slug}.jsonl"
    if not path.exists():
        return False, (f"cannot resolve: no transcript backup at {path}; "
                       f"the address stands, the excerpt does not.")
    matched = []
    total = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        total += 1
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = row.get("timestamp", "")
        try:
            local_day = datetime.fromisoformat(
                ts.replace("Z", "+00:00")).astimezone(TZ).strftime("%Y-%m-%d")
        except ValueError:
            continue
        if local_day != day:
            continue
        text = row.get("text", "")
        if phrase and phrase.lower() not in text.lower():
            continue
        matched.append(row)
    if not matched:
        return False, (f"transcript {slug}.jsonl has {total} lines but none on "
                       f"{day} (local time)"
                       + (f" matching ~\"{phrase}\"" if phrase else "")
                       + "; the address stands, no excerpt.")
    out = []
    for row in matched[:12]:
        ts = row.get("timestamp", "")
        try:
            local_ts = datetime.fromisoformat(
                ts.replace("Z", "+00:00")).astimezone(TZ).strftime("%H:%M")
        except ValueError:
            local_ts = ts
        text = " ".join(row.get("text", "").split())
        if len(text) > 300:
            text = text[:300] + " …"
        out.append(f"[{local_ts}] {row.get('speaker', '?')}: {text}")
    if len(matched) > 12:
        out.append(f"… and {len(matched) - 12} more messages that day")
    return True, "\n".join(out)


def resolve_lib(groups):
    claim_id = groups[0]
    if not LIBRARY_TOOL.exists():
        return False, f"cannot resolve: library tool not found at {LIBRARY_TOOL}"
    try:
        proc = subprocess.run(
            [sys.executable, str(LIBRARY_TOOL), "search", claim_id],
            capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"cannot resolve: library search failed ({exc})"
    hits = [ln for ln in proc.stdout.splitlines() if f"[{claim_id}]" in ln]
    if hits:
        return True, "\n".join(hits)
    return False, f"library has no claim with id {claim_id}"


def resolve_gallery(groups):
    stem = groups[0]
    path = GALLERY / f"{stem}.md"
    if not path.exists():
        return False, f"gallery item not found: {path}"
    text = path.read_text(encoding="utf-8", errors="replace")
    return True, text[:2000]


def resolve_pointer(addr):
    """Return (ok, text). url:/discord: are offline by design."""
    parsed = parse_pointer(addr)
    if not parsed:
        return False, f"malformed pointer: {addr!r}"
    kind, groups = parsed
    if kind == "file":
        return resolve_file(groups)
    if kind == "chat":
        return resolve_chat(groups)
    if kind == "lib":
        return resolve_lib(groups)
    if kind == "gallery":
        return resolve_gallery(groups)
    return True, f"{addr} — unresolved-offline (by design; follow it in its own room)"


def pointer_resolves(addr):
    ok, text = resolve_pointer(addr)
    if addr.startswith(("url:", "discord:")):
        return True, text
    return ok, text


# ---------- shared record construction ----------

def parse_opts(args):
    opts = {"pointer": []}
    i = 0
    while i < len(args):
        arg = args[i]
        if arg.startswith("--") and i + 1 < len(args):
            key = arg[2:]
            if key == "pointer":
                opts["pointer"].append(args[i + 1])
            else:
                opts[key] = args[i + 1]
            i += 2
        else:
            i += 1
    return opts


def build_record(opts, records):
    """Validate opts into a record dict (no id yet). Returns (rec, error)."""
    kind = opts.get("kind")
    if kind not in KINDS:
        return None, f"--kind must be one of {sorted(KINDS)}"
    gist = (opts.get("gist") or "").strip()
    if not gist:
        return None, "--gist is required"
    why = (opts.get("why") or "").strip()
    if not why:
        return None, "--why is required"
    walk = opts.get("walk", "none")
    if walk not in WALK_RULES:
        return None, f"--walk must be one of {sorted(WALK_RULES)}"
    addrs = opts.get("pointer", [])
    if not addrs:
        return None, "at least one --pointer is required: a record without a door is a fact bullet"
    pointers = []
    for addr in addrs:
        if not pointer_ok(addr):
            return None, f"malformed pointer: {addr!r}"
        pointers.append({"addr": addr, "verified": today()})
    supersedes = opts.get("supersedes")
    if supersedes:
        if not find_record(records, supersedes):
            return None, f"--supersedes target does not exist: {supersedes}"
    rec = {
        "kind": kind,
        "gist": gist,
        "why": why,
        "pointers": pointers,
        "walk_rule": walk,
        "created": now_iso(),
        "supersedes": supersedes,
        "status": "active",
    }
    return rec, None


def print_record(rec, view_rec=None):
    r = view_rec or rec
    status = r.get("_effective_status", rec.get("status", "active"))
    print(f"[{rec['id']}] ({rec['kind']}, {status}, walk: {rec['walk_rule']}) {rec['gist']}")
    print(f"  why: {rec['why']}")
    for ptr in rec["pointers"]:
        print(f"  -> {ptr['addr']}  (verified {ptr.get('verified')})")
    if rec.get("supersedes"):
        print(f"  supersedes: {rec['supersedes']}")
    if r.get("person"):
        print(f"  person: {r['person']} (doorway_safe: "
              f"{'true' if r.get('doorway_safe') else 'false'})")
    if r.get("_superseded_by"):
        print(f"  superseded by: {r['_superseded_by']}")
    print(f"  created: {rec['created']}")


# ---------- commands ----------

def cmd_add(args):
    opts = parse_opts(args)
    records = load_records()
    rec, err = build_record(opts, records)
    if err:
        print(f"add refused: {err}", file=sys.stderr)
        return 2
    rec = {"id": next_record_id(records), **rec}
    append_jsonl(RECORDS, rec)
    print(f"Added [{rec['id']}] ({rec['kind']}, walk: {rec['walk_rule']}): {rec['gist']}")
    return 0


def cmd_get(args):
    if not args:
        print("Usage: record.py get <id>", file=sys.stderr)
        return 2
    view = load_view()
    rec = find_record(view, args[0])
    if rec is None:
        print(f"No such record: {args[0]}", file=sys.stderr)
        return 1
    print_record(rec, rec)
    touch(rec["id"], "get")
    return 0


def cmd_list(args):
    kind = None
    if "--kind" in args:
        i = args.index("--kind")
        if i + 1 < len(args):
            kind = args[i + 1]
    view = load_view()
    shown = 0
    for rec in view:
        if kind and rec["kind"] != kind:
            continue
        shown += 1
        status = rec["_effective_status"]
        extra = ""
        if rec.get("person"):
            extra = f" · person: {rec['person']}"
            if rec.get("doorway_safe"):
                extra += " · doorway-safe"
        print(f"[{rec['id']}] ({rec['kind']}, {status}, walk: {rec['walk_rule']}){extra} "
              f"{rec['gist'][:110]}")
    print(f"{shown} record(s)")
    return 0


def cmd_search(args):
    if not args:
        print("Usage: record.py search TERM...", file=sys.stderr)
        return 2
    patterns = [re.compile(re.escape(t), re.IGNORECASE) for t in args]
    view = load_view()
    hits = 0
    for rec in view:
        haystack = " ".join(str(rec.get(k, "")) for k in ("id", "kind", "gist", "why"))
        if all(p.search(haystack) for p in patterns):
            hits += 1
            print(f"[{rec['id']}] ({rec['kind']}, walk: {rec['walk_rule']}) {rec['gist']}")
            touch(rec["id"], "search")
    if hits == 0:
        print(f"No records match: {' '.join(args)}")
    return 0


def cmd_walk(args):
    if not args:
        print("Usage: record.py walk <id> [--via walk|hot]", file=sys.stderr)
        return 2
    rid = args[0]
    via = "walk"
    if "--via" in args:
        i = args.index("--via")
        if i + 1 < len(args):
            via = args[i + 1]
    view = load_view()
    rec = find_record(view, rid)
    if rec is None:
        print(f"No such record: {rid}", file=sys.stderr)
        return 1
    print(f"Walking [{rec['id']}] ({rec['kind']}, walk rule: {rec['walk_rule']})")
    print(f"  gist: {rec['gist']}")
    print(f"  why: {rec['why']}")
    if rec["_effective_status"] == "superseded":
        print(f"  NOTE: superseded by {rec['_superseded_by']}; walk that one for current truth.")
    for ptr in rec["pointers"]:
        ok, text = resolve_pointer(ptr["addr"])
        mark = "OK" if ok else "BROKEN"
        print(f"\n  [{mark}] {ptr['addr']} (verified {ptr.get('verified')})")
        for line in text.splitlines():
            print(f"    {line}")
    touch(rec["id"], via)
    return 0


def cmd_verify(args):
    view = load_view()
    broken = 0
    checked = 0
    for rec in view:
        for ptr in rec["pointers"]:
            checked += 1
            ok, text = pointer_resolves(ptr["addr"])
            if not ok:
                broken += 1
                print(f"BROKEN [{rec['id']}] {ptr['addr']}: {text.splitlines()[0] if text else 'unresolvable'}")
    print(f"verify: {checked} pointer(s) checked across {len(view)} record(s), {broken} broken")
    if broken:
        print("Broken pointers fail loudly on purpose: fix the address or supersede the record.")
        return 1
    print("All pointers resolve.")
    return 0


def load_candidates():
    """Latest state per candidate id (append-only queue)."""
    latest = {}
    order = []
    for row in read_jsonl(CANDIDATES):
        cid = row.get("cid")
        if cid not in latest:
            order.append(cid)
        latest[cid] = row
    return [latest[cid] for cid in order]


def cmd_candidate_add(args):
    opts = parse_opts(args)
    records = load_records()
    rec, err = build_record(opts, records)
    if err:
        print(f"candidate-add refused: {err}", file=sys.stderr)
        return 2
    existing = read_jsonl(CANDIDATES)
    n = 0
    for row in existing:
        m = re.fullmatch(r"cand-(\d+)", row.get("cid", ""))
        if m:
            n = max(n, int(m.group(1)))
    cand = {"cid": f"cand-{n + 1:03d}", **rec,
            "source": opts.get("source", "extraction"),
            "proposed": now_iso(), "cand_status": "pending",
            "accepted_as": None}
    append_jsonl(CANDIDATES, cand)
    print(f"Proposed [{cand['cid']}] (candidate, NOT committed): {cand['gist']}")
    print("Candidates never enter the record on their own; a resident accepts them.")
    return 0


def cmd_candidate_list(args):
    cands = load_candidates()
    shown = 0
    for cand in cands:
        if cand.get("cand_status") != "pending":
            continue
        shown += 1
        print(f"[{cand['cid']}] ({cand['kind']}, walk: {cand['walk_rule']}, "
              f"source: {cand.get('source')}) {cand['gist'][:110]}")
    print(f"{shown} pending candidate(s)")
    return 0


def cmd_candidate_accept(args):
    if not args:
        print("Usage: record.py candidate-accept <cid>", file=sys.stderr)
        return 2
    cid = args[0]
    cand = None
    for row in load_candidates():
        if row["cid"] == cid:
            cand = row
    if cand is None:
        print(f"No such candidate: {cid}", file=sys.stderr)
        return 1
    if cand.get("cand_status") != "pending":
        print(f"Candidate {cid} is already {cand.get('cand_status')}", file=sys.stderr)
        return 1
    records = load_records()
    opts = {"kind": cand["kind"], "gist": cand["gist"], "why": cand["why"],
            "walk": cand["walk_rule"],
            "pointer": [p["addr"] for p in cand["pointers"]],
            "supersedes": cand.get("supersedes")}
    rec, err = build_record(opts, records)
    if err:
        print(f"candidate-accept refused: {err}", file=sys.stderr)
        return 2
    rec = {"id": next_record_id(records), **rec}
    append_jsonl(RECORDS, rec)
    accepted = dict(cand)
    accepted["cand_status"] = "accepted"
    accepted["accepted_as"] = rec["id"]
    append_jsonl(CANDIDATES, accepted)
    print(f"Accepted [{cid}] -> [{rec['id']}] ({rec['kind']}, walk: {rec['walk_rule']}): {rec['gist']}")
    return 0


# ---------- people extension ----------

def cmd_tag(args):
    if not args:
        print("Usage: record.py tag <id> --person SLUG [--doorway-safe]",
              file=sys.stderr)
        return 2
    rid = args[0]
    person = None
    doorway_safe = "--doorway-safe" in args
    if "--person" in args:
        i = args.index("--person")
        if i + 1 < len(args):
            person = args[i + 1]
    if not person:
        print("tag refused: --person SLUG is required", file=sys.stderr)
        return 2
    if find_record(load_records(), rid) is None:
        print(f"tag refused: no such record: {rid}", file=sys.stderr)
        return 1
    people = load_people()
    if person not in people:
        print(f"tag refused: no such person in people.json: {person}",
              file=sys.stderr)
        return 1
    row = {"id": rid, "person": person, "doorway_safe": doorway_safe,
           "ts": now_iso()}
    append_jsonl(TAGS, row)
    print(f"Tagged [{rid}] person: {person} "
          f"(doorway_safe: {'true' if doorway_safe else 'false'})")
    return 0


def cmd_doorway(args):
    if not args:
        print("Usage: record.py doorway <person-slug>", file=sys.stderr)
        return 2
    slug = args[0]
    people = load_people()
    if slug not in people:
        print(f"No such person: {slug}", file=sys.stderr)
        return 1
    person = people[slug]
    print(f"{person.get('name', slug)} ({slug})")
    handles = person.get("handles") or {}
    for platform in sorted(handles):
        print(f"  {platform}: {handles[platform]}")
    print()
    view = load_view()
    shown = 0
    withheld = 0
    for rec in view:
        if rec.get("person") != slug:
            continue
        if rec.get("doorway_safe"):
            shown += 1
            print_record(rec, rec)
            print()
        else:
            withheld += 1
    if shown == 0:
        print("(no doorway-safe records)")
        print()
    print(f"{withheld} withheld (not doorway-safe)")
    return 0


# ---------- hot index ----------

def hot_scores():
    view = load_view()
    touches = read_jsonl(ACCESS)
    now = datetime.now(TZ)
    scores = {}
    for t in touches:
        rid = t.get("id")
        if rid not in {r["id"] for r in view}:
            continue
        try:
            ts = datetime.fromisoformat(t["ts"])
        except (KeyError, ValueError):
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=TZ)
        age_days = max(0.0, (now - ts).total_seconds() / 86400.0)
        weight = TOUCH_WEIGHTS.get(t.get("via"), 1.0)
        scores[rid] = scores.get(rid, 0.0) + weight * math.pow(0.5, age_days / HALF_LIFE_DAYS)
    ranked = []
    for rec in view:
        if rec["_effective_status"] != "active":
            continue
        try:
            created = datetime.fromisoformat(rec["created"])
            if created.tzinfo is None:
                created = created.replace(tzinfo=TZ)
        except (KeyError, ValueError):
            created = now
        pinned = rec["kind"] == "episode" and (now - created) < timedelta(days=GRACE_DAYS)
        ranked.append((rec, scores.get(rec["id"], 0.0), pinned))
    ranked.sort(key=lambda x: (not x[2], -x[1], x[0]["id"]))
    return ranked


def title_of(rec):
    gist = " ".join(rec["gist"].split())
    return gist if len(gist) <= 70 else gist[:67] + "…"


def cmd_hot(args):
    ranked = hot_scores()
    print(f"Hot index (top {HOT_LIMIT}, half-life {HALF_LIFE_DAYS:.0f}d, "
          f"weights walk/get 1.0, search 0.5, hot 0.25):")
    for rec, score, pinned in ranked[:HOT_LIMIT]:
        pin = " [pinned: fresh episode]" if pinned else ""
        print(f"  [{rec['id']}] score {score:.3f}{pin} — {title_of(rec)}")
    if not ranked:
        print("  (no active records)")
    return 0


def cmd_render_hot(args):
    ranked = hot_scores()
    lines = ["<!-- record hot index: title + pointer + walk_rule only. "
             "Pointers and tone; no gist bodies, no private content. -->",
             "## Hot records", ""]
    for rec, score, pinned in ranked[:HOT_LIMIT]:
        first = rec["pointers"][0]["addr"] if rec["pointers"] else "(no pointer)"
        lines.append(f"- [{rec['id']}] {title_of(rec)} → {first} · walk: {rec['walk_rule']}")
    if not ranked:
        lines.append("- (none)")
    HOT_PREVIEW.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {HOT_PREVIEW} with {min(len(ranked), HOT_LIMIT)} hot record(s).")
    return 0


# ---------- validate ----------

def validate_record_shape(rec, where, problems):
    rid = rec.get("id", "?")
    for field in ("id", "kind", "gist", "why", "pointers", "walk_rule",
                  "created", "supersedes", "status"):
        if field not in rec:
            problems.append(f"{where} {rid}: missing field {field}")
    if rec.get("kind") not in KINDS:
        problems.append(f"{where} {rid}: kind {rec.get('kind')!r} not in {sorted(KINDS)}")
    if rec.get("walk_rule") not in WALK_RULES:
        problems.append(f"{where} {rid}: walk_rule {rec.get('walk_rule')!r} not in {sorted(WALK_RULES)}")
    if not isinstance(rec.get("gist"), str) or not rec.get("gist", "").strip():
        problems.append(f"{where} {rid}: gist empty")
    if not isinstance(rec.get("why"), str) or not rec.get("why", "").strip():
        problems.append(f"{where} {rid}: why empty")
    pointers = rec.get("pointers")
    if not isinstance(pointers, list) or not pointers:
        problems.append(f"{where} {rid}: pointers must be a non-empty list")
    else:
        for ptr in pointers:
            if not isinstance(ptr, dict) or not pointer_ok(ptr.get("addr", "")):
                problems.append(f"{where} {rid}: malformed pointer {ptr!r}")
            elif not valid_date(str(ptr.get("verified", ""))):
                problems.append(f"{where} {rid}: pointer verified date invalid: {ptr.get('verified')!r}")


def cmd_validate(args):
    problems = []
    records = []
    if RECORDS.exists():
        for i, line in enumerate(RECORDS.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                problems.append(f"records.jsonl line {i}: invalid JSON ({exc})")
    seen = {}
    for rec in records:
        rid = rec.get("id")
        if not re.fullmatch(r"rec-\d{3,}", str(rid)):
            problems.append(f"records: id {rid!r} does not match rec-NNN")
        elif rid in seen:
            problems.append(f"records: duplicate id {rid}")
        else:
            seen[rid] = rec
        validate_record_shape(rec, "records", problems)
    # Supersede chain sanity: target exists, no self, no cycles, one successor each.
    successors = {}
    for rec in records:
        sup = rec.get("supersedes")
        if sup is None:
            continue
        if sup == rec.get("id"):
            problems.append(f"records {rec.get('id')}: supersedes itself")
        elif sup not in seen:
            problems.append(f"records {rec.get('id')}: supersedes missing record {sup}")
        if sup in successors:
            problems.append(f"records: {sup} superseded by both {successors[sup]} and {rec.get('id')}")
        successors[sup] = rec.get("id")
    for rec in records:
        chain, cur = set(), rec.get("id")
        while cur in successors:
            if cur in chain:
                problems.append(f"records: supersede cycle at {cur}")
                break
            chain.add(cur)
            cur = successors[cur]
    cands = read_jsonl(CANDIDATES) if CANDIDATES.exists() else []
    for cand in cands:
        if not cand.get("cid"):
            problems.append("candidates: row without cid")
    # People registry + tag overlay: ids and slugs must resolve.
    people = {}
    if PEOPLE.exists():
        try:
            people = json.loads(PEOPLE.read_text(encoding="utf-8"))
            if not isinstance(people, dict):
                problems.append("people.json: top level must be an object")
                people = {}
        except json.JSONDecodeError as exc:
            problems.append(f"people.json: invalid JSON ({exc})")
    if TAGS.exists():
        for i, line in enumerate(TAGS.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                problems.append(f"record_tags.jsonl line {i}: invalid JSON ({exc})")
                continue
            if row.get("id") not in seen:
                problems.append(
                    f"record_tags line {i}: tag for missing record {row.get('id')!r}")
            if row.get("person") not in people:
                problems.append(
                    f"record_tags line {i}: unknown person slug {row.get('person')!r}")
    if problems:
        print("Record validation FAILED:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    active = sum(1 for r in load_view() if r["_effective_status"] == "active")
    print(f"Record OK: {len(records)} record(s) in the log, {active} active, "
          f"{len(cands)} candidate row(s), ids unique, supersede chains sane, pointers well-formed, "
          f"people registry and tag overlay resolve.")
    return 0


def main(argv):
    if len(argv) < 2:
        print(__doc__.strip())
        return 2
    command, args = argv[1], argv[2:]
    dispatch = {
        "add": cmd_add, "get": cmd_get, "list": cmd_list,
        "search": cmd_search, "walk": cmd_walk, "verify": cmd_verify,
        "candidate-add": cmd_candidate_add,
        "candidate-list": cmd_candidate_list,
        "candidate-accept": cmd_candidate_accept,
        "tag": cmd_tag, "doorway": cmd_doorway,
        "hot": cmd_hot, "render-hot": cmd_render_hot,
        "validate": cmd_validate,
    }
    if command not in dispatch:
        print(f"Unknown command: {command}\n\n{__doc__.strip()}", file=sys.stderr)
        return 2
    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    return dispatch[command](args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
