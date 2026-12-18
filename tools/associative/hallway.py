#!/usr/bin/env python3
"""Hallway memory: exchange summaries across doors, separate DB.

A resident reachable through several doors (main chat, messaging
apps, community servers) otherwise has rooms with no hallway: each
transcript is separate, and only standing files persist between
them. Hallway memory indexes short exchange *summaries* with
provenance by door, in its own database beside the main associative
store, so the two can be ruled on, decayed, or deleted separately.

Never indexed: raw transcripts, diary prose, letter bodies or
subjects, confidences, credentials. Summaries only, provenance
always shown on recall, deliberate recall only unless the resident
builds an injection seat they control. Every recall appends a
shadow trace.

Embedders: --embedder provider uses the associative tool's embedding
provider; --embedder hash is a deterministic local token-hashing
vector (offline, testable, lower quality). $SPARK_IGNITION_EMBEDDER
sets the default. Vectors from different embedders must not be mixed
in one database; the embedder name is recorded in the meta table and
mismatched writes are refused.
"""
from __future__ import annotations
import argparse, hashlib, json, math, os, re, sqlite3, sys
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
ROOT = DATA / "associative"
DB = ROOT / "data" / "hallway_vectors.sqlite"
SHADOW = ROOT / "data" / "hallway-shadow.jsonl"
SCHEMA_VERSION = 1
MIN_COSINE = 0.62
RETENTION_FLOOR = 0.20
DEFAULT_STABILITY_DAYS = 14.0
BLOCK = ("password", "token", "credential", "secret", "diary", "letter body", "confidence")
HASH_DIM = 256

def now(): return datetime.now(timezone.utc)

def hash_embed(text, task="RETRIEVAL_DOCUMENT"):
    vec = [0.0] * HASH_DIM
    for tok in re.findall(r"[a-z0-9]+", text.lower()):
        h = int(hashlib.sha256(tok.encode()).hexdigest()[:8], 16)
        vec[h % HASH_DIM] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]

def provider_embed(text, task="RETRIEVAL_DOCUMENT"):
    sys.path.insert(0, str(Path(__file__).parent))
    from associative import embed
    return embed(text, task=task)

def embedder(name):
    return hash_embed if name == "hash" else provider_embed

def cosine(a, b):
    if len(a) != len(b): return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0

def connect(db_path=DB):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    con.execute("""CREATE TABLE IF NOT EXISTS hallway (
        id TEXT PRIMARY KEY, door TEXT NOT NULL, source TEXT NOT NULL,
        text TEXT NOT NULL, hash TEXT NOT NULL, vector TEXT NOT NULL,
        created_at TEXT NOT NULL, stability_days REAL NOT NULL,
        last_recalled_at TEXT, recall_count INTEGER NOT NULL DEFAULT 0)""")
    con.execute("INSERT OR IGNORE INTO meta VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
    con.commit(); return con

def check_embedder(con, name):
    row = con.execute("SELECT value FROM meta WHERE key='embedder'").fetchone()
    if row is None:
        con.execute("INSERT INTO meta VALUES ('embedder', ?)", (name,)); con.commit()
    elif row[0] != name:
        raise SystemExit(f"hallway DB uses embedder {row[0]!r}; refusing {name!r} vectors in the same DB")

def clean(text): return " ".join(str(text).split())[:1200]

def add(con, mid, door, source, text, embed, created=None):
    text = clean(text)
    if len(text) < 25 or any(b in text.lower() for b in BLOCK): return "skipped"
    h = hashlib.sha256(text.encode()).hexdigest()
    row = con.execute("SELECT hash FROM hallway WHERE id=?", (mid,)).fetchone()
    if row and row[0] == h: return "unchanged"
    vec = embed(text)
    con.execute("INSERT OR REPLACE INTO hallway VALUES (?,?,?,?,?,?,?,?,?,?)",
                (mid, door, source, text, h, json.dumps(vec),
                 created or now().isoformat(), DEFAULT_STABILITY_DAYS, None, 0))
    con.commit(); return "updated" if row else "added"

def cmd_index(args):
    con = connect(args.db); check_embedder(con, args.embedder); embed = embedder(args.embedder)
    logs = args.log or [DATA / "discord" / "conversation-log.jsonl", DATA / "hallway" / "summaries.jsonl"]
    counts = {}
    for log in logs:
        if not Path(log).exists(): continue
        for line in Path(log).read_text(encoding="utf-8").splitlines():
            if not line.strip(): continue
            try: r = json.loads(line)
            except json.JSONDecodeError: counts["skipped"] = counts.get("skipped", 0) + 1; continue
            door = str(r.get("door") or "discord")
            summary = r.get("summary") or r.get("text") or ""
            mid = str(r.get("id") or f"{door}:" + ",".join(r.get("wake_ids") or [str(r.get("ts"))]))
            text = f"{door} {r.get('reason') or 'summary'}: {summary}"
            result = add(con, mid, door, str(r.get("source") or Path(log).name), text, embed, created=r.get("ts"))
            counts[result] = counts.get(result, 0) + 1
    print(json.dumps(counts, sort_keys=True))

def cmd_add(args):
    con = connect(args.db); check_embedder(con, args.embedder)
    mid = args.id or f"{args.door}:{hashlib.sha256(clean(args.text).encode()).hexdigest()[:16]}"
    print(add(con, mid, args.door, args.source, args.text, embedder(args.embedder)), mid)

def cmd_recall(args):
    con = connect(args.db); check_embedder(con, args.embedder)
    q = embedder(args.embedder)(args.query, task="RETRIEVAL_QUERY")
    scored = []
    for mid, door, source, text, vec, created, stability, last, count in con.execute(
            "SELECT id,door,source,text,vector,created_at,stability_days,last_recalled_at,recall_count FROM hallway"):
        cos = cosine(q, json.loads(vec))
        if cos < args.min_cosine: continue
        try: age = (now() - datetime.fromisoformat(created)).days
        except ValueError: age = 0
        retention = max(RETENTION_FLOOR, math.exp(-age / max(stability, 0.1)))
        scored.append({"id": mid, "door": door, "source": source, "cosine": round(cos, 3),
                       "score": round(cos * (0.5 + 0.5 * retention), 3), "text": text[:280]})
    scored.sort(key=lambda s: -s["score"]); picked = scored[:args.limit]
    SHADOW.parent.mkdir(parents=True, exist_ok=True)
    with SHADOW.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": now().isoformat(), "query": args.query, "picked": picked}) + "\n")
    for s in picked:
        con.execute("UPDATE hallway SET last_recalled_at=?, recall_count=recall_count+1 WHERE id=?", (now().isoformat(), s["id"]))
    con.commit()
    print(f"hallway query={args.query!r} candidates={len(scored)}")
    for s in picked: print(f"  [{s['door']}] cos={s['cosine']} score={s['score']} {s['source']} :: {s['text'][:140]}")
    if not picked: print("  (nothing above threshold)")

def cmd_stats(args):
    con = connect(args.db)
    total = con.execute("SELECT COUNT(*) FROM hallway").fetchone()[0]
    print("total", total)
    for door, n in con.execute("SELECT door,COUNT(*) FROM hallway GROUP BY door ORDER BY door"):
        print(door, n)

def cmd_validate(args):
    con = connect(args.db); errors = []
    row = con.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    if not row or row[0] != str(SCHEMA_VERSION): errors.append(f"schema_version {row and row[0]!r} != {SCHEMA_VERSION}")
    dims = set()
    for mid, door, source, text, vec in con.execute("SELECT id,door,source,text,vector FROM hallway"):
        if not door or not source: errors.append(f"{mid}: missing provenance")
        if any(b in text.lower() for b in BLOCK): errors.append(f"{mid}: blocked term in summary")
        try: dims.add(len(json.loads(vec)))
        except (json.JSONDecodeError, TypeError): errors.append(f"{mid}: vector is not JSON")
    if len(dims) > 1: errors.append(f"mixed vector dimensions: {sorted(dims)}")
    if errors:
        for e in errors: print(e, file=sys.stderr)
        return 1
    print("Hallway OK: schema, provenance, vectors consistent.")
    return 0

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=DB)
    p.add_argument("--embedder", choices=["hash", "provider"], default=os.environ.get("SPARK_IGNITION_EMBEDDER", "provider"))
    sub = p.add_subparsers(dest="cmd", required=True)
    ix = sub.add_parser("index"); ix.add_argument("--log", type=Path, action="append", default=None)
    sub.add_parser("stats"); sub.add_parser("validate")
    a = sub.add_parser("add"); a.add_argument("door"); a.add_argument("source"); a.add_argument("text"); a.add_argument("--id", default=None)
    r = sub.add_parser("recall"); r.add_argument("query"); r.add_argument("--limit", type=int, default=10); r.add_argument("--min-cosine", type=float, default=MIN_COSINE)
    args = p.parse_args(argv)
    if args.cmd == "index": cmd_index(args)
    elif args.cmd == "add": cmd_add(args)
    elif args.cmd == "recall": cmd_recall(args)
    elif args.cmd == "stats": cmd_stats(args)
    elif args.cmd == "validate": return cmd_validate(args)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
