#!/usr/bin/env python3
import os
"""Build a dated zip of everything that matters for the resident.

Usage: backup.py [--date YYYY-MM-DD]
Prints JSON: zip path, size, sha256, file count.
Keeps the newest 4 local zips in ../out/.
Secrets, credentials, browser data, and regenerable bulk are excluded.
"""

import hashlib
import json
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

HOME = Path.home()
DATA = Path(os.environ.get("SPARK_IGNITION_DATA", Path(__file__).resolve().parents[2] / "data"))
BASE = DATA / "backup"
OUT = BASE / "out"

INCLUDE = [
    "SOUL.md", "IDENTITY.md", "USER.md", "MEMORY.md", "AGENTS.md", "TOOLS.md",
    "memory",
    "workspace/house-repo/data",
    "workspace/house-repo/templates",
    "workspace/house-repo/standing",
    "workspace/goals",
    "workspace/your_files",
    "workspace/user",
    "workspace/proactivity",
    "workspace/custom-skills",
    "workspace/custom-connectors",
    "workspace/house-repo/README.md",
    "workspace/house-repo/tools",
]

EXCLUDE_DIRS = {".git", "__pycache__", ".ssh", ".aws", ".gnupg", "node_modules", "out"}
EXCLUDE_FILE_RE = re.compile(
    r"(^\.env|secret|credential|\.pem$|\.key$|^id_rsa|token|password)",
    re.IGNORECASE,
)


def collect():
    files = []
    for rel in INCLUDE:
        path = HOME / rel
        if not path.exists():
            continue
        if path.is_file():
            if not EXCLUDE_FILE_RE.search(path.name):
                files.append(path)
            continue
        for candidate in sorted(path.rglob("*")):
            if not candidate.is_file():
                continue
            if any(part in EXCLUDE_DIRS for part in candidate.relative_to(HOME).parts):
                continue
            if EXCLUDE_FILE_RE.search(candidate.name):
                continue
            files.append(candidate)
    return files


def main(argv):
    date = datetime.now().astimezone().strftime("%Y-%m-%d")
    if "--date" in argv:
        date = argv[argv.index("--date") + 1]
    OUT.mkdir(parents=True, exist_ok=True)
    zip_path = OUT / f"resident-backup-{date}.zip"
    files = collect()
    manifest = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "date": date,
        "file_count": len(files),
        "files": [],
    }
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            arcname = str(path.relative_to(HOME))
            data = path.read_bytes()
            manifest["files"].append({
                "path": arcname,
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            })
            zf.writestr(arcname, data)
        zf.writestr("MANIFEST.json", json.dumps(manifest, indent=2) + "\n")
    # Verify the zip reads back cleanly.
    with zipfile.ZipFile(zip_path) as zf:
        bad = zf.testzip()
        names = zf.namelist()
    if bad is not None:
        print(json.dumps({"ok": False, "error": f"corrupt member: {bad}"}))
        return 1
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    # Keep newest 4 local zips.
    zips = sorted(OUT.glob("resident-backup-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in zips[4:]:
        old.unlink()
    print(json.dumps({
        "ok": True,
        "zip": str(zip_path),
        "name": zip_path.name,
        "size_bytes": zip_path.stat().st_size,
        "sha256": digest,
        "file_count": len(files),
        "zip_members": len(names),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
