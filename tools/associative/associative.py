#!/usr/bin/env python3
import os
"""Associative memory tryout: shadow-mode recall for the resident's house.

Adapted from a local-first companion platform. Diary prose and
letter bodies are never indexed. Embeddings via gemini-embedding-2
through the secure credential surrogate.
"""
import hashlib
import json
import math
import sqlite3
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HOME = Path.home()
DATA = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
ROOT = DATA / "associative"
DB = ROOT / "data/memory_vectors.sqlite"
SHADOW = ROOT / "data/shadow.jsonl"
MODEL = "gemini-embedding-2"
HOST = "generativelanguage.googleapis.com"

MIN_COSINE = 0.62
RETENTION_FLOOR = 0.20
SOURCE_WEIGHTS = {"mistake": 1.10, "personal": 1.05, "stm": 0.95,
                  "external": 0.85, "ltm": 1.0}
CLASS_CAPS = {"mistake": 2, "ltm": 4, "stm": 4}


def now():
    return datetime.now(timezone.utc)


def embed(text, task="RETRIEVAL_DOCUMENT"):
    sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
    from dynamic_credentials import add_surrogate_to_request, read_json_response

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            raise RuntimeError("redirect refused")

    body = json.dumps({
        "model": f"models/{MODEL}",
        "content": {"parts": [{"text": text[:8000]}]},
        "taskType": task,
    }).encode()
    req = urllib.request.Request(
        f"https://{HOST}/v1beta/models/{MODEL}:embedContent",
        data=body, headers={"Content-Type": "application/json"})
    add_surrogate_to_request(req, "custom.gemini-embeddings",
                             allowed_hosts=[HOST])
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=60) as r:
        data = read_json_response(r)
    return data["embedding"]["values"]


def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS memories (
        id TEXT PRIMARY KEY, class TEXT, source TEXT, trust TEXT,
        text TEXT, hash TEXT, vector TEXT, created_at TEXT,
        stability_days REAL, last_recalled_at TEXT, recall_count INTEGER, private INTEGER DEFAULT 0
    )""")
    cols=[r[1] for r in con.execute("PRAGMA table_info(memories)")]
    if "private" not in cols: con.execute("ALTER TABLE memories ADD COLUMN private INTEGER DEFAULT 0")
    return con


def chunks_from_file(path, cls, source, trust="personal"):
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8", errors="ignore")
    out, buf = [], []
    for para in text.split("\n\n"):
        para = para.strip()
        if len(para) < 40:
            continue
        buf.append(para)
        if sum(len(b) for b in buf) > 900:
            out.append("\n\n".join(buf))
            buf = []
    if buf:
        out.append("\n\n".join(buf))
    return [(f"{source}:{i}", cls, source, trust, c)
            for i, c in enumerate(out)]


# Never indexed: diary prose, letter bodies, private scratchpad.
NEVER_INDEX_PARTS = {"diary", "mail", "letters", "private-scratchpad"}


def collect():
    items = []
    lib = DATA / "library"
    for f in sorted(lib.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        claims = data if isinstance(data, list) else data.get("claims", [])
        for c in claims:
            text = c.get("text") or c.get("claim") or ""
            if len(text) < 25:
                continue
            cls = "mistake" if f.stem == "mistakes" else "ltm"
            items.append((f"library:{c.get('id', f.stem)}", cls,
                          f"library/{f.name}", "personal", text))
    learnings = lib / "learnings"
    for item in sorted(learnings.glob("*/*.md")) + sorted(
            learnings.glob("*/skills/*/SKILL.md")):
        if item.name == "README.md":
            continue
        rel = item.relative_to(lib).as_posix()
        items += chunks_from_file(item, "ltm", f"library/{rel}")
    house = DATA / "house"
    for name, cls in [("TRYOUTS.md", "ltm"), ("tryouts-evidence.md", "ltm"),
                      ("EMOTIONS.md", "ltm"), ("CONTEXT.md", "ltm")]:
        items += chunks_from_file(house / name, cls, f"house/{name}")
    for name in ["SOUL.md", "IDENTITY.md"]:
        items += chunks_from_file(HOME / name, "ltm", name)
    leisure = DATA / "leisure"
    log = leisure / "log/LEISURE-LOG.md"
    items += chunks_from_file(log, "stm", "leisure/log", trust="personal")
    for item in sorted(leisure.glob("storage/*/items/*.md")):
        items += chunks_from_file(
            item, "stm", f"leisure/{item.parent.parent.name}/{item.name}",
            trust="external")
    items = [i for i in items
             if not (set(Path(i[2]).parts) & NEVER_INDEX_PARTS)]
    items=[i+(0,) if len(i)==5 else i for i in items]
    items += collect_transcripts()
    return items

PRIVATE_ROOMS={"bedroom","studio","wellness","private","group-chat"}
def collect_transcripts():
    out=[]; tdir=DATA/"transcripts/chats"
    if not tdir.exists(): return out
    for f in sorted(tdir.glob("*.jsonl")):
        room=f.stem; private=1 if room in PRIVATE_ROOMS else 0
        buf=[]
        for line in f.read_text(encoding="utf-8",errors="ignore").splitlines():
            try:m=json.loads(line)
            except Exception:continue
            txt=(m.get("text") or "").strip()
            if len(txt)<20: continue
            buf.append(f"{m.get('timestamp','')} {m.get('speaker','')}: {txt}")
            if sum(len(b) for b in buf)>900:
                out.append((f"transcript:{room}:{len(out)}","stm",f"transcripts/{room}","personal","\n".join(buf),private));buf=[]
        if buf: out.append((f"transcript:{room}:{len(out)}","stm",f"transcripts/{room}","personal","\n".join(buf),private))
    return out


def cmd_index():
    con = connect()
    items = collect()
    added = updated = skipped = 0
    for mid, cls, source, trust, text, private in items:
        h = hashlib.sha256(text.encode()).hexdigest()
        row = con.execute("SELECT hash FROM memories WHERE id=?",
                          (mid,)).fetchone()
        if row and row[0] == h:
            skipped += 1
            continue
        vec = embed(text)
        stability = 7.0 if cls == "stm" else 30.0
        con.execute(
            "INSERT OR REPLACE INTO memories VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (mid, cls, source, trust, text, h, json.dumps(vec),
             now().isoformat(), stability, None, 0, private))
        con.commit()
        if row:
            updated += 1
        else:
            added += 1
    current_ids = {i[0] for i in items}
    existing_ids = {r[0] for r in con.execute("SELECT id FROM memories")}
    stale = existing_ids - current_ids
    pruned = 0
    if stale and len(items) >= 100 and len(stale) <= max(50, len(existing_ids) // 2):
        con.executemany("DELETE FROM memories WHERE id=?", [(s,) for s in stale])
        con.commit(); pruned = len(stale)
    elif stale:
        print(f"prune skipped: {len(stale)} stale rows look like a broken collect")
    print(f"indexed: {added} new, {updated} updated, {skipped} unchanged, "
          f"{pruned} pruned, {len(items)} total corpus chunks")


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def cmd_recall(query, mode="shadow", private=False):
    con = connect()
    qvec = embed(query, task="RETRIEVAL_QUERY")
    rows = con.execute(
        "SELECT id,class,source,trust,text,vector,created_at,"
        "stability_days,last_recalled_at,recall_count,COALESCE(private,0) FROM memories" + ("" if private else " WHERE COALESCE(private,0)=0")
    ).fetchall()
    scored = []
    for (mid, cls, source, trust, text, vec, created, stability,
         last_recalled, recall_count, priv) in rows:
        cos = cosine(qvec, json.loads(vec))
        if cos < MIN_COSINE:
            continue
        age_days = (now() - datetime.fromisoformat(created)).days
        retention = max(RETENTION_FLOOR,
                        math.exp(-age_days / max(stability, 0.1)))
        weight_key = "mistake" if cls == "mistake" else (
            "external" if trust == "external" else
            "stm" if cls == "stm" else "personal")
        score = cos * SOURCE_WEIGHTS[weight_key] * (0.5 + 0.5 * retention)
        scored.append({"id": mid, "class": cls, "source": source,
                       "trust": trust, "cosine": round(cos, 3),
                       "score": round(score, 3),
                       "text": text[:280]})
    scored.sort(key=lambda s: -s["score"])
    picked, counts = [], {}
    for s in scored:
        cap = CLASS_CAPS.get(s["class"], 4)
        if counts.get(s["class"], 0) >= cap:
            continue
        picked.append(s)
        counts[s["class"]] = counts.get(s["class"], 0) + 1
        if len(picked) >= 10:
            break
    trace = {"at": now().isoformat(), "mode": mode, "query": query,
             "candidates": len(scored), "picked": picked}
    SHADOW.parent.mkdir(parents=True, exist_ok=True)
    with SHADOW.open("a", encoding="utf-8") as f:
        f.write(json.dumps(trace) + "\n")
    # spaced strengthening
    for s in picked:
        row = con.execute(
            "SELECT stability_days,last_recalled_at,recall_count "
            "FROM memories WHERE id=?", (s["id"],)).fetchone()
        stability, last_recalled, recall_count = row
        if last_recalled:
            hours = (now() - datetime.fromisoformat(last_recalled)
                     ).total_seconds() / 3600
            if hours >= 12:
                stability = min(365.0, stability * 1.45)
        con.execute(
            "UPDATE memories SET stability_days=?, last_recalled_at=?, "
            "recall_count=? WHERE id=?",
            (stability, now().isoformat(), recall_count + 1, s["id"]))
    con.commit()
    print(f"mode={mode} query={query!r} candidates={len(scored)}")
    for s in picked:
        print(f"  [{s['class']}/{s['trust']}] cos={s['cosine']} "
              f"score={s['score']} {s['source']} :: {s['text'][:140]}")
    if not picked:
        print("  (nothing above threshold)")


def cmd_stats():
    con = connect()
    for cls, n in con.execute(
            "SELECT class, COUNT(*) FROM memories GROUP BY class"):
        print(f"{cls}: {n}")
    total = con.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
    print(f"total: {total}")
    traces = 0
    if SHADOW.exists():
        traces = sum(1 for _ in SHADOW.open(encoding="utf-8"))
    print(f"shadow traces: {traces}")


def cmd_traces(n=5):
    if not SHADOW.exists():
        print("no traces yet")
        return
    lines = SHADOW.read_text(encoding="utf-8").strip().splitlines()
    for line in lines[-n:]:
        t = json.loads(line)
        print(f"{t['at']} [{t['mode']}] {t['query']!r} -> "
              f"{len(t['picked'])} picked of {t['candidates']}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "stats"
    if cmd == "index":
        cmd_index()
    elif cmd == "recall":
        mode = "shadow"
        args = sys.argv[2:]
        private="--private" in args; args=[a for a in args if a!="--private"]
        if "--mode" in args:
            i = args.index("--mode")
            mode = args[i + 1]
            args = args[:i] + args[i + 2:]
        cmd_recall(" ".join(args), mode, private=private)
    elif cmd == "traces":
        cmd_traces(int(sys.argv[2]) if len(sys.argv) > 2 else 5)
    else:
        cmd_stats()
