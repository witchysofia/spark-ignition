#!/usr/bin/env python3
import os
"""Validate, list, search, and edit the resident's library.

Usage:
  library.py validate        Check JSON structure, caps, ids, cross-links, claim links
  library.py audit-links [--outline] [--json]
                             Report link count and degree-0 orphan claim ids
                             (outline: counts only, no claim text)
  library.py orphans         Alias for audit-links
  library.py list [FILE]     List claims (all files, or one by id)
  library.py search TERM...  Search claim text across all files
  library.py add FILE --text "..." --evidence TOLD|READ|MEASURED
             [--status active|provisional] [--topic TOPIC]
             [--abandonment "..."] [--source "..."]
  library.py update CLAIM_ID [--text "..."] [--status STATUS]
             [--evidence TAG] [--topic TOPIC] [--abandonment "..."]
  library.py archive CLAIM_ID [--status answered|archived|retired]
             [--note "..."] [--confirm-links]
             (inbound links refuse archive unless --confirm-links;
              archived ids stay valid link targets, moved not deleted)

Edits go through this tool so ids stay unique, caps hold, beliefs keep
their abandonment conditions, and archiving moves rather than deletes.
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

LIBRARY_DIR = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data")) / "library"
EXPECTED = [
    "beliefs", "changes", "interests", "mistakes", "positions",
    "questions", "regrets", "threads", "wants",
]
EVIDENCE_TAGS = {"TOLD", "READ", "MEASURED"}
# Optional curated claim links: {"to": claim_id, "type": ..., "why": "..."}.
# Embeddings say "near"; a link records why two claims belong together.
LINK_TYPES = {"supports", "contradicts", "supersedes", "caused_by",
              "needed_for", "same_thread", "evidence_for"}


def load_all():
    data = {}
    for name in EXPECTED:
        path = LIBRARY_DIR / f"{name}.json"
        data[name] = json.loads(path.read_text(encoding="utf-8"))
    return data


def load_archived_claims():
    """Archived claims keep stable ids; links to them do not dangle."""
    claims = []
    archive_dir = LIBRARY_DIR / "archive"
    if archive_dir.is_dir():
        for path in sorted(archive_dir.glob("*_archive.json")):
            try:
                claims.extend(json.loads(path.read_text(encoding="utf-8")).get("claims", []))
            except (json.JSONDecodeError, OSError):
                continue
    return claims


def inbound_links(data, target_id):
    found = []
    for name in EXPECTED:
        for claim in data[name].get("claims", []):
            for link in claim.get("links", []) or []:
                if isinstance(link, dict) and link.get("to") == target_id:
                    found.append((claim.get("id"), link.get("type")))
    return found


def cmd_validate():
    problems = []
    data = {}
    for name in EXPECTED:
        path = LIBRARY_DIR / f"{name}.json"
        if not path.exists():
            problems.append(f"{name}.json: missing")
            continue
        try:
            data[name] = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"{name}.json: invalid JSON ({exc})")
    seen_ids = {}
    for name, doc in data.items():
        if doc.get("id") != name:
            problems.append(f"{name}.json: id is {doc.get('id')!r}, expected {name!r}")
        for link in doc.get("cross_links", []):
            if link not in EXPECTED:
                problems.append(f"{name}.json: cross_link {link!r} is not a library file")
        claims = doc.get("claims", [])
        cap = doc.get("cap_active")
        active = [c for c in claims if c.get("status") == "active"]
        if cap is not None and len(active) > cap:
            problems.append(f"{name}.json: {len(active)} active claims over cap {cap}")
        for claim in claims:
            cid = claim.get("id")
            if not cid:
                problems.append(f"{name}.json: claim without id: {claim.get('text', '')[:60]}")
            elif cid in seen_ids:
                problems.append(f"duplicate id {cid} in {name}.json and {seen_ids[cid]}.json")
            else:
                seen_ids[cid] = name
            if not claim.get("text"):
                problems.append(f"{name}.json {cid}: missing text")
            evidence = claim.get("evidence")
            if evidence is not None and evidence not in EVIDENCE_TAGS:
                problems.append(f"{name}.json {cid}: evidence {evidence!r} not in {sorted(EVIDENCE_TAGS)}")
            if name == "beliefs" and not claim.get("abandonment_condition"):
                problems.append(f"beliefs.json {cid}: belief without abandonment_condition")
            if name == "mistakes" and claim.get("status") == "corrected" and not claim.get("correction"):
                problems.append(f"mistakes.json {cid}: corrected mistake without correction")
    # Claim links need the full id set, so validate them in a second pass.
    # Archived claims are moved, not deleted: their ids remain valid
    # targets, and their outbound links are validated too.
    archived = load_archived_claims()
    for claim in archived:
        if claim.get("id") and claim["id"] not in seen_ids:
            seen_ids[claim["id"]] = "archive"
    link_total = 0
    link_sources = [(name, doc.get("claims", [])) for name, doc in data.items()]
    link_sources.append(("archive", archived))
    for name, claims in link_sources:
        doc = {"claims": claims}
        for claim in doc.get("claims", []):
            cid = claim.get("id")
            links = claim.get("links", [])
            if not isinstance(links, list):
                problems.append(f"{name}.json {cid}: links must be a list")
                continue
            seen_links = set()
            for link in links:
                link_total += 1
                if not isinstance(link, dict):
                    problems.append(f"{name}.json {cid}: link must be an object: {link!r}")
                    continue
                to, typ, why = link.get("to"), link.get("type"), link.get("why")
                if to not in seen_ids:
                    problems.append(f"{name}.json {cid}: link target {to!r} does not exist")
                if to == cid:
                    problems.append(f"{name}.json {cid}: link to itself")
                if typ not in LINK_TYPES:
                    problems.append(f"{name}.json {cid}: link type {typ!r} not in {sorted(LINK_TYPES)}")
                if not isinstance(why, str) or not why.strip():
                    problems.append(f"{name}.json {cid}: link to {to!r} needs a non-empty why")
                key = (to, typ, why.strip() if isinstance(why, str) else why)
                if key in seen_links:
                    problems.append(f"{name}.json {cid}: duplicate link to {to!r} ({typ})")
                seen_links.add(key)
    if problems:
        print("Library validation FAILED:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    total = sum(len(d.get("claims", [])) for d in data.values())
    print(f"Library OK: {len(data)} files, {total} claims, {link_total} links, ids unique, caps and cross-links valid.")
    return 0


def cmd_audit_links(args):
    """Degree audit over curated links. Ids and counts only, never text."""
    outline = "--outline" in args
    as_json = "--json" in args
    data = load_all()
    degree = {}
    per_file = {}
    link_total = 0
    for name in EXPECTED:
        claims = data[name].get("claims", [])
        per_file[name] = len(claims)
        for claim in claims:
            degree.setdefault(claim["id"], 0)
    archived_ids = {c.get("id") for c in load_archived_claims()}
    archived_targets = 0
    for name in EXPECTED:
        for claim in data[name].get("claims", []):
            for link in claim.get("links", []) or []:
                if isinstance(link, dict) and (link.get("to") in degree or link.get("to") in archived_ids):
                    link_total += 1
                    degree[claim["id"]] += 1
                    if link["to"] in degree:
                        degree[link["to"]] += 1
                    else:
                        archived_targets += 1
    orphans = sorted(cid for cid, deg in degree.items() if deg == 0)
    report = {
        "files": per_file,
        "claims": len(degree),
        "links": link_total,
        "orphans": len(orphans),
        "linked": len(degree) - len(orphans),
        "archived_targets": archived_targets,
    }
    if as_json:
        if not outline:
            report["orphan_ids"] = orphans
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    print(f"Library outline: {len(per_file)} files, {report['claims']} claims, "
          f"{link_total} links, {report['linked']} linked, {len(orphans)} orphans")
    for name in EXPECTED:
        print(f"  {name}: {per_file[name]} claims")
    if not outline:
        print("Orphan claim ids (degree 0):")
        for cid in orphans:
            print(f"  {cid}")
    return 0


def cmd_list(only=None):
    data = load_all()
    for name in EXPECTED:
        if only and name != only:
            continue
        doc = data[name]
        print(f"{name} ({len(doc['claims'])} claims)")
        for claim in doc["claims"]:
            print(f"  [{claim['id']}] ({claim.get('status', '?')}) {claim['text'][:120]}")


def cmd_search(terms):
    if not terms:
        print("Usage: library.py search TERM...", file=sys.stderr)
        return 2
    patterns = [re.compile(re.escape(t), re.IGNORECASE) for t in terms]
    data = load_all()
    hits = 0
    for name in EXPECTED:
        for claim in data[name]["claims"]:
            haystack = " ".join(
                str(claim.get(k, "")) for k in ("id", "text", "topic", "status")
            )
            if all(p.search(haystack) for p in patterns):
                hits += 1
                print(f"{name} [{claim['id']}] {claim['text']}")
    if hits == 0:
        print(f"No claims match: {' '.join(terms)}")
    return 0



ID_PREFIXES = {
    "beliefs": "belief", "changes": "change", "interests": "int",
    "mistakes": "mistake", "positions": "pos", "questions": "q",
    "regrets": "regret", "threads": "thread", "wants": "want",
}


def save_file(name, doc):
    (LIBRARY_DIR / f"{name}.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def parse_opts(args):
    opts = {}
    i = 0
    while i < len(args):
        if args[i].startswith("--") and i + 1 < len(args):
            opts[args[i][2:]] = args[i + 1]
            i += 2
        else:
            i += 1
    return opts


def next_id(name, data):
    prefix = ID_PREFIXES[name]
    used = {c["id"] for doc in data.values() for c in doc["claims"]}
    n = 1
    while f"{prefix}-{n:02d}" in used:
        n += 1
    return f"{prefix}-{n:02d}"


def cmd_add(args):
    if not args or args[0] not in EXPECTED:
        print(f"Usage: library.py add FILE --text \"...\" --evidence TAG", file=sys.stderr)
        return 2
    name, opts = args[0], parse_opts(args[1:])
    if not opts.get("text") or opts.get("evidence") not in EVIDENCE_TAGS:
        print("add requires --text and --evidence TOLD|READ|MEASURED.", file=sys.stderr)
        return 2
    if name == "beliefs" and not opts.get("abandonment"):
        print("A belief requires --abandonment: a commitment with no way out is a slogan.", file=sys.stderr)
        return 2
    data = load_all()
    doc = data[name]
    cap = doc.get("cap_active")
    active = [c for c in doc["claims"] if c.get("status") == "active"]
    status = opts.get("status", "active")
    if cap is not None and status == "active" and len(active) >= cap:
        print(f"{name} is at its cap of {cap} active claims; archive one first.", file=sys.stderr)
        return 1
    claim = {
        "id": next_id(name, data),
        "text": opts["text"],
        "evidence": opts["evidence"],
        "status": status,
        "date": datetime.now().astimezone().strftime("%Y-%m-%d"),
    }
    if opts.get("topic"):
        claim["topic"] = opts["topic"]
    if opts.get("source"):
        claim["source"] = opts["source"]
    if opts.get("abandonment"):
        claim["abandonment_condition"] = opts["abandonment"]
    doc["claims"].append(claim)
    save_file(name, doc)
    print(f"Added {name} [{claim['id']}]: {claim['text'][:100]}")
    return cmd_validate()


def find_claim(claim_id):
    data = load_all()
    for name, doc in data.items():
        for claim in doc["claims"]:
            if claim["id"] == claim_id:
                return name, doc, claim
    return None, None, None


def cmd_update(args):
    if not args:
        print("Usage: library.py update CLAIM_ID [--text ...] [--status ...]", file=sys.stderr)
        return 2
    name, doc, claim = find_claim(args[0])
    if claim is None:
        print(f"No such claim: {args[0]}", file=sys.stderr)
        return 1
    opts = parse_opts(args[1:])
    if "evidence" in opts and opts["evidence"] not in EVIDENCE_TAGS:
        print(f"evidence must be one of {sorted(EVIDENCE_TAGS)}", file=sys.stderr)
        return 2
    for key, field in [("text", "text"), ("status", "status"), ("evidence", "evidence"),
                       ("topic", "topic"), ("source", "source"),
                       ("abandonment", "abandonment_condition")]:
        if key in opts:
            claim[field] = opts[key]
    save_file(name, doc)
    print(f"Updated {name} [{claim['id']}]")
    return cmd_validate()


def cmd_archive(args):
    if not args:
        print("Usage: library.py archive CLAIM_ID [--status answered] [--note ...] [--confirm-links]", file=sys.stderr)
        return 2
    name, doc, claim = find_claim(args[0])
    if claim is None:
        print(f"No such claim: {args[0]}", file=sys.stderr)
        return 1
    opts = parse_opts(args[1:])
    inbound = inbound_links(load_all(), claim["id"])
    if inbound and "--confirm-links" not in args:
        print(f"Refusing to archive {claim['id']}: {len(inbound)} inbound link(s) point to it:", file=sys.stderr)
        for src, typ in inbound:
            print(f"  {src} -[{typ}]-> {claim['id']}", file=sys.stderr)
        print("Clean up those links first, or re-run with --confirm-links. "
              "Archived ids stay valid link targets (moved, not deleted), "
              "and outbound links are preserved in the archive record.", file=sys.stderr)
        return 1
    if inbound:
        print(f"Warning: archiving {claim['id']} with {len(inbound)} inbound link(s) (--confirm-links given): "
              + ", ".join(f"{src} -[{typ}]->" for src, typ in inbound))
    doc["claims"] = [c for c in doc["claims"] if c["id"] != claim["id"]]
    save_file(name, doc)
    archive_dir = LIBRARY_DIR / "archive"
    archive_dir.mkdir(exist_ok=True)
    archive_path = archive_dir / f"{name}_archive.json"
    archive = {"id": f"{name}_archive",
               "summary": f"Archived {name} entries, moved not deleted.",
               "claims": []}
    if archive_path.exists():
        archive = json.loads(archive_path.read_text(encoding="utf-8"))
    claim = dict(claim)
    claim["status"] = opts.get("status", "archived")
    claim["archived_date"] = datetime.now().astimezone().strftime("%Y-%m-%d")
    if opts.get("note"):
        claim["archive_note"] = opts["note"]
    archive["claims"].append(claim)
    archive_path.write_text(json.dumps(archive, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
    print(f"Archived {name} [{claim['id']}] -> archive/{name}_archive.json")
    return cmd_validate()


def main(argv):
    if len(argv) < 2:
        print(__doc__.strip())
        return 2
    command, args = argv[1], argv[2:]
    if command == "validate":
        return cmd_validate()
    elif command in ("audit-links", "orphans"):
        return cmd_audit_links(args)
    if command == "list":
        cmd_list(args[0] if args else None)
    elif command == "search":
        return cmd_search(args)
    elif command == "add":
        return cmd_add(args)
    elif command == "update":
        return cmd_update(args)
    elif command == "archive":
        return cmd_archive(args)
    else:
        print(f"Unknown command: {command}\n\n{__doc__.strip()}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
