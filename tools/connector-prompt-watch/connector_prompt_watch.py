#!/usr/bin/env python3
"""Connector and conditional-prompt watch with private content tracking.

Hashes alone prove that steering surfaces moved. This tool also keeps a
local, content-addressed copy of each unique watched body so a later check
can produce a real diff. Bodies live under snapshots/private-blobs/ as
gzip files with restrictive permissions. They are resident data, never
repo furniture: keep them out of git, public summaries, and backups.

Commands:
  baseline  store current bodies and write a new manifest
  check     compare current surfaces with the latest manifest; store new
            bodies and write a private diff when anything changed
  validate  verify every blob referenced by the latest manifest
  status    summarize the latest manifest and content store

Configuration is optional JSON in
$SPARK_IGNITION_CONNECTOR_WATCH_CONFIG:
  {"sources": [{"label": "connectors", "path": "/opt/hatch/connectors",
                "names": ["CONNECTOR.md", "connector.yaml"]},
               {"label": "private-prompts", "path": "/opt/hatch-private/prompts"}]}

A source without "names" watches every file below it, except session
directories. Data lands in $SPARK_IGNITION_DATA/connector-prompt-watch,
or <repo>/data/connector-prompt-watch when the variable is unset.
"""
from __future__ import annotations

import argparse
import difflib
import gzip
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

SCHEMA_VERSION = 2
DATA_ROOT = Path(os.environ.get(
    "SPARK_IGNITION_DATA",
    Path(__file__).resolve().parents[2] / "data",
))
ROOT = DATA_ROOT / "connector-prompt-watch"
SNAPSHOTS = ROOT / "snapshots"
BLOBS = SNAPSHOTS / "private-blobs"
DIFFS = SNAPSHOTS / "private-diffs"
LOG = ROOT / "log.jsonl"
TZ = ZoneInfo(os.environ.get("SPARK_IGNITION_TZ", "UTC"))

DEFAULT_SOURCES = [
    {
        "label": "connectors",
        "path": "/opt/hatch/connectors",
        "names": ["CONNECTOR.md", "connector.yaml", "manifest.yaml"],
    },
    {"label": "hatch-private-prompts", "path": "/opt/hatch-private/prompts"},
    {
        "label": "skills",
        "path": "/opt/muse/skills",
        "names": ["SKILL.md"],
    },
]

# Deliberately narrow, high-confidence secret shapes. A match quarantines
# that body: hash and size are tracked, content is not stored.
SECRET_PATTERNS = [
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----"),
    re.compile(rb"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(rb"\bgh[pousr]_[A-Za-z0-9_]{30,}\b"),
    re.compile(rb"\bsk-[A-Za-z0-9_-]{32,}\b"),
    re.compile(rb"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{24,}"),
    re.compile(
        rb"(?i)\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|password|"
        rb"client[_-]?secret)\s*[:=]\s*[\"']?[A-Za-z0-9._~+/=-]{16,}"
    ),
]


def now() -> datetime:
    return datetime.now(TZ)


def ensure_private_dirs() -> None:
    for path in (ROOT, SNAPSHOTS, BLOBS, DIFFS):
        path.mkdir(parents=True, exist_ok=True)
        try:
            path.chmod(0o700)
        except OSError:
            pass


def atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    tmp.write_bytes(data)
    try:
        tmp.chmod(mode)
    except OSError:
        pass
    tmp.replace(path)
    try:
        path.chmod(mode)
    except OSError:
        pass


def load_sources() -> list[dict]:
    config_path = os.environ.get("SPARK_IGNITION_CONNECTOR_WATCH_CONFIG")
    if not config_path:
        return DEFAULT_SOURCES
    payload = json.loads(Path(config_path).read_text(encoding="utf-8"))
    sources = payload.get("sources") if isinstance(payload, dict) else None
    if not isinstance(sources, list) or not sources:
        raise ValueError("connector watch config needs a non-empty sources list")
    for source in sources:
        if not isinstance(source, dict) or not source.get("label") or not source.get("path"):
            raise ValueError("each connector watch source needs label and path")
        names = source.get("names")
        if names is not None and (
            not isinstance(names, list) or not all(isinstance(name, str) for name in names)
        ):
            raise ValueError("source names must be a list of file names")
    return sources


def blob_path(digest: str) -> Path:
    return BLOBS / digest[:2] / f"{digest}.gz"


def secret_scan(data: bytes) -> bool:
    return any(pattern.search(data) for pattern in SECRET_PATTERNS)


def store_blob(digest: str, data: bytes) -> bool:
    """Store one body. Return True when a new blob was written."""
    dest = blob_path(digest)
    if dest.exists():
        return False
    ensure_private_dirs()
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        dest.parent.chmod(0o700)
    except OSError:
        pass
    atomic_write(dest, gzip.compress(data, mtime=0), mode=0o600)
    return True


def read_blob(digest: str) -> bytes | None:
    path = blob_path(digest)
    if not path.exists():
        return None
    try:
        return gzip.decompress(path.read_bytes())
    except (OSError, EOFError):
        return None


def collect(store_content: bool = True) -> tuple[dict, dict[str, bytes]]:
    """Read watched surfaces.

    Returns (manifest, bodies_by_key). Bodies are kept in memory only for
    diff generation during this process; durable copies are the blobs.
    """
    files: dict[str, dict] = {}
    bodies: dict[str, bytes] = {}
    missing: list[str] = []
    sources = load_sources()
    stored = quarantined = 0

    if store_content:
        ensure_private_dirs()

    for source in sources:
        label = str(source["label"])
        base = Path(str(source["path"])).expanduser()
        names = source.get("names")
        wanted = set(names) if names else None
        if not base.exists():
            missing.append(str(base))
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if wanted is not None and path.name not in wanted:
                continue
            if "/sessions/" in str(path) or "/session/" in str(path):
                continue
            key = f"{label}:{path.relative_to(base)}"
            try:
                data = path.read_bytes()
            except OSError as exc:
                missing.append(f"{path}: {exc}")
                continue
            digest = hashlib.sha256(data).hexdigest()
            quarantined_body = secret_scan(data)
            entry = {
                "sha256": digest,
                "bytes": len(data),
                "content_tracked": not quarantined_body,
                "secret_scan": "quarantined" if quarantined_body else "clean",
            }
            if quarantined_body:
                quarantined += 1
            else:
                bodies[key] = data
                if store_content and store_blob(digest, data):
                    stored += 1
            files[key] = entry

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": now().isoformat(),
        "sources": [str(source["path"]) for source in sources],
        "missing": missing,
        "files": files,
        "content_tracking": {
            "enabled": True,
            "store": "snapshots/private-blobs",
            "tracked_files": sum(
                1 for entry in files.values() if entry["content_tracked"]
            ),
            "quarantined_files": quarantined,
            "new_blobs_stored": stored,
        },
    }
    return manifest, bodies


def latest_manifest_path() -> Path | None:
    if not SNAPSHOTS.exists():
        return None
    snaps = sorted(
        SNAPSHOTS.glob("manifest-*.json"),
        key=lambda path: (path.stat().st_mtime, path.name),
    )
    return snaps[-1] if snaps else None


def load_manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_manifest(manifest: dict) -> Path:
    ensure_private_dirs()
    stamp = now().strftime("%Y-%m-%d-%H%M%S")
    dest = SNAPSHOTS / f"manifest-{stamp}.json"
    counter = 1
    while dest.exists():
        dest = SNAPSHOTS / f"manifest-{stamp}-{counter}.json"
        counter += 1
    atomic_write(
        dest,
        (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode(),
        mode=0o600,
    )
    return dest


def log(entry: dict) -> None:
    ensure_private_dirs()
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    try:
        LOG.chmod(0o600)
    except OSError:
        pass


def decode(data: bytes) -> str | None:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def render_diff(old: dict, current: dict, bodies: dict[str, bytes],
                added: list[str], removed: list[str], changed: list[str]) -> str:
    old_files = old.get("files", {})
    current_files = current.get("files", {})
    sections: list[str] = []

    for key in added:
        entry = current_files[key]
        header = f"ADDED {key} sha256={entry['sha256']} bytes={entry['bytes']}"
        if not entry.get("content_tracked", True):
            sections.append(header + "\n[content quarantined by secret scan]\n")
            continue
        text = decode(bodies.get(key, b""))
        if text is None:
            sections.append(header + "\n[binary content tracked]\n")
            continue
        diff = difflib.unified_diff(
            [], text.splitlines(), fromfile="/dev/null", tofile=key, lineterm=""
        )
        sections.append(header + "\n" + "\n".join(diff) + "\n")

    for key in removed:
        entry = old_files[key]
        header = f"REMOVED {key} sha256={entry['sha256']} bytes={entry['bytes']}"
        old_body = read_blob(entry["sha256"])
        if old_body is None:
            sections.append(header + "\n[old content unavailable: hash-only baseline]\n")
            continue
        text = decode(old_body)
        if text is None:
            sections.append(header + "\n[binary content was tracked]\n")
            continue
        diff = difflib.unified_diff(
            text.splitlines(), [], fromfile=key, tofile="/dev/null", lineterm=""
        )
        sections.append(header + "\n" + "\n".join(diff) + "\n")

    for key in changed:
        old_entry = old_files[key]
        entry = current_files[key]
        header = (
            f"CHANGED {key}\n"
            f"  old sha256={old_entry['sha256']} bytes={old_entry['bytes']}\n"
            f"  new sha256={entry['sha256']} bytes={entry['bytes']}"
        )
        if not entry.get("content_tracked", True):
            sections.append(header + "\n[new content quarantined by secret scan]\n")
            continue
        old_body = read_blob(old_entry["sha256"])
        if old_body is None:
            sections.append(header + "\n[old content unavailable: hash-only baseline]\n")
            continue
        old_text = decode(old_body)
        new_text = decode(bodies.get(key, b""))
        if old_text is None or new_text is None:
            sections.append(header + "\n[binary content tracked]\n")
            continue
        diff = difflib.unified_diff(
            old_text.splitlines(), new_text.splitlines(),
            fromfile=f"{key} (baseline)", tofile=f"{key} (current)", lineterm=""
        )
        sections.append(header + "\n" + "\n".join(diff) + "\n")

    return "\n".join(sections)


def baseline() -> int:
    manifest, _ = collect(store_content=True)
    dest = write_manifest(manifest)
    entry = {
        "at": manifest["generated_at"],
        "result": "baseline",
        "snapshot": dest.name,
        "files": len(manifest["files"]),
        "missing": manifest["missing"],
        "content_tracking": manifest["content_tracking"],
    }
    log(entry)
    print(json.dumps(entry, indent=2, sort_keys=True))
    return 0


def check(hook: bool = False) -> int:
    snap = latest_manifest_path()
    current, bodies = collect(store_content=True)
    if snap is None:
        print(json.dumps({
            "result": "no-baseline",
            "files": len(current["files"]),
            "content_tracking": current["content_tracking"],
        }, indent=2, sort_keys=True))
        return 2

    old = load_manifest(snap)
    old_files = old.get("files", {})
    current_files = current["files"]
    added = sorted(set(current_files) - set(old_files))
    removed = sorted(set(old_files) - set(current_files))
    changed = sorted(
        key for key in set(current_files) & set(old_files)
        if current_files[key]["sha256"] != old_files[key]["sha256"]
    )
    result = "changed" if added or removed or changed or current["missing"] else "unchanged"

    diff_file = None
    if result == "changed":
        ensure_private_dirs()
        stamp = now().strftime("%Y-%m-%d-%H%M%S")
        diff_path = DIFFS / f"diff-{stamp}.diff"
        counter = 1
        while diff_path.exists():
            diff_path = DIFFS / f"diff-{stamp}-{counter}.diff"
            counter += 1
        rendered = render_diff(old, current, bodies, added, removed, changed)
        atomic_write(diff_path, rendered.encode(), mode=0o600)
        diff_file = str(diff_path.relative_to(ROOT))

    entry = {
        "at": current["generated_at"],
        "result": result,
        "baseline": snap.name,
        "files": len(current_files),
        "added": added,
        "removed": removed,
        "changed": changed,
        "missing": current["missing"],
        "content_tracking": current["content_tracking"],
        "diff_file": diff_file,
    }
    if not hook:
        log(entry)
    print(json.dumps(entry, indent=2, sort_keys=True))
    return 1 if result == "changed" else 0


def validate() -> int:
    snap = latest_manifest_path()
    if snap is None:
        print("NO BASELINE: run baseline first")
        return 2
    manifest = load_manifest(snap)
    missing_blobs: list[str] = []
    corrupt_blobs: list[str] = []
    tracked = quarantined = legacy_hash_only = 0
    seen: set[str] = set()
    for key, entry in manifest.get("files", {}).items():
        if "content_tracked" not in entry:
            legacy_hash_only += 1
            continue
        if not entry.get("content_tracked", False):
            quarantined += 1
            continue
        tracked += 1
        digest = entry["sha256"]
        if digest in seen:
            continue
        seen.add(digest)
        body = read_blob(digest)
        if body is None:
            missing_blobs.append(key)
        elif hashlib.sha256(body).hexdigest() != digest:
            corrupt_blobs.append(key)
    payload = {
        "result": "ok" if not missing_blobs and not corrupt_blobs else "bad",
        "baseline": snap.name,
        "files": len(manifest.get("files", {})),
        "tracked_files": tracked,
        "unique_blobs": len(seen),
        "quarantined_files": quarantined,
        "legacy_hash_only_files": legacy_hash_only,
        "missing_blobs": missing_blobs,
        "corrupt_blobs": corrupt_blobs,
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload["result"] == "ok" else 1


def status() -> int:
    snap = latest_manifest_path()
    blob_files = list(BLOBS.rglob("*.gz")) if BLOBS.exists() else []
    payload = {
        "root": str(ROOT),
        "baseline": snap.name if snap else None,
        "blob_files": len(blob_files),
        "blob_bytes": sum(path.stat().st_size for path in blob_files),
    }
    if snap:
        manifest = load_manifest(snap)
        payload.update({
            "generated_at": manifest.get("generated_at"),
            "files": len(manifest.get("files", {})),
            "content_tracking": manifest.get("content_tracking"),
        })
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=["baseline", "check", "validate", "status"]
    )
    parser.add_argument(
        "--hook", action="store_true",
        help="check without appending to the log; hook owns reporting",
    )
    args = parser.parse_args(argv)
    if args.command == "baseline":
        return baseline()
    if args.command == "check":
        return check(hook=args.hook)
    if args.command == "validate":
        return validate()
    return status()


if __name__ == "__main__":
    raise SystemExit(main())
