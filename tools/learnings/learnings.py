#!/usr/bin/env python3
"""Validate, list, and search first-person learnings by kind.

Data root: $SPARK_IGNITION_DATA or <repo>/data. Entries live in
data/library/learnings/<kind>/*.md; skills live inside each kind at
<kind>/skills/<name>/SKILL.md and point back to the entry that
earned them. This checks shape and links, not whether an entry was
earned. That judgment stays with the resident.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

DATA = Path(os.environ.get(
    "SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
BASE = Path(os.environ.get("LEARNINGS_ROOT", DATA / "library" / "learnings"))
KINDS = ["ai-and-agency", "programming", "craft-and-making",
         "language-and-words", "world-and-people", "self"]
FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def frontmatter(text):
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}
    out = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            out[key.strip()] = value.strip()
    return out


def entries():
    found = []
    for kind in KINDS:
        root = BASE / kind
        if root.exists():
            found.extend(p for p in sorted(root.glob("*.md"))
                         if p.name != "README.md")
    return found


def skills():
    found = []
    for kind in KINDS:
        root = BASE / kind / "skills"
        if root.exists():
            found.extend(sorted(root.glob("*/SKILL.md")))
    return found


def check_links(path, text, errors):
    for target in LINK_RE.findall(text):
        if target.startswith(("http://", "https://", "#", "mailto:")):
            continue
        clean = target.split("#", 1)[0]
        if clean and not (path.parent / clean).resolve().exists():
            errors.append(f"{path.relative_to(BASE)}: broken link {target}")


def validate():
    errors = []
    for kind in KINDS:
        root = BASE / kind
        if not root.is_dir():
            errors.append(f"missing kind folder: {kind}")
            continue
        if not (root / "skills").is_dir():
            errors.append(f"{kind}: missing skills/ folder")
    for path in entries():
        text = path.read_text(encoding="utf-8")
        meta = frontmatter(text)
        rel = path.relative_to(BASE)
        for key in ("kind", "topic", "first_learned", "confidence"):
            if not meta.get(key):
                errors.append(f"{rel}: missing frontmatter {key}")
        if meta.get("kind") and meta["kind"] != path.parent.name:
            errors.append(f"{rel}: kind {meta['kind']} != folder {path.parent.name}")
        if meta.get("skill") and not (path.parent / meta["skill"]).exists():
            errors.append(f"{rel}: skill link missing {meta['skill']}")
        check_links(path, text, errors)
    for path in skills():
        text = path.read_text(encoding="utf-8")
        meta = frontmatter(text)
        rel = path.relative_to(BASE)
        for key in ("name", "description", "learning"):
            if not meta.get(key):
                errors.append(f"{rel}: missing frontmatter {key}")
        if meta.get("learning") and not (path.parent / meta["learning"]).resolve().exists():
            errors.append(f"{rel}: learning link missing {meta['learning']}")
        check_links(path, text, errors)
    if errors:
        print("INVALID learnings:")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"OK learnings: {len(entries())} entries, {len(skills())} skills, {len(KINDS)} kinds")
    return 0


def list_all():
    for path in entries():
        meta = frontmatter(path.read_text(encoding="utf-8"))
        print(f"{path.relative_to(BASE)} — {meta.get('topic', '')} ({meta.get('first_learned', '')})")
    for path in skills():
        meta = frontmatter(path.read_text(encoding="utf-8"))
        print(f"{path.relative_to(BASE)} — skill {meta.get('name', '')}")
    return 0


def search(terms):
    if not terms:
        print("usage: learnings.py search TERM...")
        return 2
    needle = " ".join(terms).lower()
    hits = 0
    for path in entries() + skills():
        text = path.read_text(encoding="utf-8")
        if needle in text.lower() or needle in str(path.relative_to(BASE)).lower():
            hits += 1
            for line in text.splitlines():
                if needle in line.lower():
                    print(f"{path.relative_to(BASE)}: {line.strip()}")
                    break
    if not hits:
        print("no learnings matched")
    return 0


def main(argv):
    if not argv or argv[0] == "validate":
        return validate()
    if argv[0] == "list":
        return list_all()
    if argv[0] == "search":
        return search(argv[1:])
    print(__doc__.strip())
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
