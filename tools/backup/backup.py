#!/usr/bin/env python3
"""Build a dated zip of everything that matters for the resident.

Usage: backup.py [--date YYYY-MM-DD] [--full] [--dry-run] [--strict]
                 [--home DIR] [--data-root DIR] [--out DIR]
                 [--config FILE] [--include PATH ...]

Default (automatic): light seed, no media bulk. --full is manual
only and includes media. Prints JSON with zip path, size, sha256,
file count, and any configured include paths that were missing.
Missing includes are reported, never silently skipped; --strict
fails instead of producing a partial seed.

Roots are configurable so the tool works before and after a house
converges onto one data root:
- home: $SPARK_IGNITION_HOME or the user's home directory.
  Include paths are relative to home unless absolute.
- data root: --data-root, $SPARK_IGNITION_DATA, or <repo>/data.
  The data root is always included (as its home-relative path when
  possible, otherwise under data/ in the zip).
- config: JSON file (see backup-config.example.json) overriding
  include, exclude_dirs, exclude_paths, media_exts, media_dirs, keep,
  retention {keep_daily, keep_sunday_weeklies}. Local prune uses
  retention.py: newest dailies plus Sunday weeklies.
  --include on the command line replaces the configured include list.
Secrets, credentials, browser data, and regenerable bulk are excluded.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, sys, zipfile
from datetime import datetime
from pathlib import Path

SCHEMA_VERSION = 2
DEFAULT_INCLUDE = [
    "SOUL.md", "IDENTITY.md", "USER.md", "MEMORY.md", "AGENTS.md", "TOOLS.md",
    "memory", "workspace/goals", "workspace/your_files", "workspace/user",
    "workspace/proactivity", "workspace/custom-skills", "workspace/custom-connectors",
]
DEFAULT_EXCLUDE_DIRS = {".git", "__pycache__", ".ssh", ".aws", ".gnupg", "node_modules", "out", "default_dances", ".frames", ".thumbnails", ".uploads", "render", "private-blobs", "private-diffs", "private-scratchpad"}
EXCLUDE_FILE_RE = re.compile(r"(^\.env|secret|credential|\.pem$|\.key$|^id_rsa|token|password)", re.IGNORECASE)
DEFAULT_MEDIA_EXTS = {".mp4", ".webm", ".mov", ".mp3", ".wav", ".ogg", ".m4a"}
IMAGE_EXTS = {".webp", ".png", ".jpg", ".jpeg", ".gif"}
DEFAULT_MEDIA_DIRS = {"workspace/avatars", "workspace/user"}

def load_config(path):
    cfg = {}
    if path:
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(cfg, dict): raise ValueError("backup config must be a JSON object")
    return cfg

def resolve(home, raw):
    p = Path(raw).expanduser()
    return p if p.is_absolute() else home / p

def arcname(home, path):
    try: return str(path.resolve().relative_to(home.resolve()))
    except ValueError: return "data/" + path.name if path.is_file() else "data/" + "/".join(path.resolve().parts[-2:])

def collect(home, data_root, out_dir, include, exclude_dirs, exclude_paths, media_exts, media_dirs, full=False):
    files, missing, seen = [], [], set()
    roots = [(raw, resolve(home, raw)) for raw in include]
    # Data root always included, even if the include list predates it.
    if all(data_root.resolve() != p.resolve() for _, p in roots if p.exists()):
        roots.append(("<data-root>", data_root))
    out_resolved = out_dir.resolve()
    for raw, path in roots:
        if not path.exists():
            missing.append(raw); continue
        candidates = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
        for cand in candidates:
            resolved = cand.resolve()
            if resolved in seen: continue
            try:
                if resolved.is_relative_to(out_resolved): continue
            except AttributeError:
                if str(resolved).startswith(str(out_resolved) + os.sep): continue
            rel_home = None
            try: rel_home = str(resolved.relative_to(home.resolve()))
            except ValueError: pass
            if rel_home in exclude_paths: continue
            parts = Path(rel_home).parts if rel_home else resolved.parts
            if any(part in exclude_dirs for part in parts): continue
            if EXCLUDE_FILE_RE.search(cand.name): continue
            if not full:
                suffix = cand.suffix.lower()
                if suffix in media_exts: continue
                if rel_home and suffix in IMAGE_EXTS and "portrait" not in cand.name:
                    if any(rel_home == d or rel_home.startswith(d + "/") for d in media_dirs): continue
            seen.add(resolved); files.append(cand)
    return files, missing

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", default=datetime.now().astimezone().strftime("%Y-%m-%d"))
    parser.add_argument("--full", action="store_true", help="include media bulk (manual only)")
    parser.add_argument("--dry-run", action="store_true", help="report what would be included, write nothing")
    parser.add_argument("--strict", action="store_true", help="fail if any include path is missing")
    parser.add_argument("--home", type=Path, default=Path(os.environ.get("SPARK_IGNITION_HOME", Path.home())))
    parser.add_argument("--data-root", type=Path, default=Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data")))
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--include", nargs="+", default=None, help="replace include list (home-relative or absolute)")
    parser.add_argument("--keep", type=int, default=None)
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    home, data_root = args.home.expanduser(), args.data_root.expanduser()
    out_dir = args.out or (data_root / "backup" / "out")
    include = args.include or cfg.get("include") or DEFAULT_INCLUDE
    exclude_dirs = set(cfg.get("exclude_dirs") or DEFAULT_EXCLUDE_DIRS)
    exclude_paths = set(cfg.get("exclude_paths") or [])
    media_exts = {e.lower() for e in (cfg.get("media_exts") or DEFAULT_MEDIA_EXTS)}
    media_dirs = set(cfg.get("media_dirs") or DEFAULT_MEDIA_DIRS)
    retention = cfg.get("retention") or {}
    keep_daily = args.keep or int(retention.get("keep_daily") or cfg.get("keep") or 7)
    keep_sundays = retention.get("keep_sunday_weeklies")
    files, missing = collect(home, data_root, out_dir, include, exclude_dirs, exclude_paths, media_exts, media_dirs, full=args.full)
    names = sorted(arcname(home, f) for f in files)
    if args.strict and missing:
        print(json.dumps({"ok": False, "error": "missing include paths", "missing_includes": missing, "retention_pruned": prune_names}, indent=2)); return 1
    if args.dry_run:
        print(json.dumps({"ok": True, "dry_run": True, "full": args.full, "file_count": len(files), "missing_includes": missing, "files": names}, indent=2)); return 0
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / (f"resident-backup-full-{args.date}.zip" if args.full else f"resident-backup-{args.date}.zip")
    manifest = {"schema_version": SCHEMA_VERSION, "created_at": datetime.now().astimezone().isoformat(timespec="seconds"), "date": args.date, "full": args.full, "file_count": len(files), "missing_includes": missing, "files": []}
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            name = arcname(home, path); data = path.read_bytes()
            manifest["files"].append({"path": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
            zf.writestr(name, data)
        zf.writestr("MANIFEST.json", json.dumps(manifest, indent=2) + "\n")
    with zipfile.ZipFile(zip_path) as zf:
        bad = zf.testzip(); members = zf.namelist()
    if bad is not None:
        print(json.dumps({"ok": False, "error": f"corrupt member: {bad}"})); return 1
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    # Local retention: newest keep_daily dailies plus Sunday weeklies.
    # Full/manual zips never match the daily pattern and are kept.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from retention import plan as retention_plan
    zip_names = [p.name for p in out_dir.glob("resident-backup-*.zip")]
    prune_names = retention_plan(zip_names, keep_daily, keep_sundays)["prune"]
    for name in prune_names: (out_dir / name).unlink()
    print(json.dumps({"ok": True, "zip": str(zip_path), "name": zip_path.name, "size_bytes": zip_path.stat().st_size, "sha256": digest, "file_count": len(files), "zip_members": len(members), "full": args.full, "missing_includes": missing, "retention_pruned": prune_names}, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
