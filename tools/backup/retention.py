#!/usr/bin/env python3
"""Backup retention planner: keep newest dailies plus Sunday weeklies.

Pure filename/date logic so local prune and remote-storage prune use
the same rule. Default lived shape: keep newest 7 daily backups plus
Sunday weeklies; older non-Sunday dailies are prune candidates.
Full/manual backups are never pruned by this planner.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date

DATE_RE = re.compile(r"resident-backup-(\d{4}-\d{2}-\d{2})\.zip$")


def plan(names, keep_daily=7, keep_sunday_weeklies=None):
    dated = []
    other = []
    for name in names:
        match = DATE_RE.search(name)
        if not match:
            other.append(name)
            continue
        try:
            when = date.fromisoformat(match.group(1))
        except ValueError:
            other.append(name)
            continue
        dated.append((when, name))
    dated.sort(reverse=True)
    keep, prune = [], []
    sundays_kept = 0
    for index, (when, name) in enumerate(dated):
        is_sunday = when.weekday() == 6
        if index < keep_daily:
            keep.append(name)
            if is_sunday:
                sundays_kept += 1
        elif is_sunday and (keep_sunday_weeklies is None
                            or sundays_kept < keep_sunday_weeklies):
            keep.append(name)
            sundays_kept += 1
        else:
            prune.append(name)
    return {"keep": sorted(keep), "prune": sorted(prune),
            "other": sorted(other), "keep_daily": keep_daily,
            "keep_sunday_weeklies": keep_sunday_weeklies}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", help="backup filenames")
    parser.add_argument("--keep-daily", type=int, default=7)
    parser.add_argument("--keep-sunday-weeklies", type=int, default=None,
                        help="omit to keep all Sunday weeklies")
    args = parser.parse_args()
    print(json.dumps(plan(args.names, args.keep_daily,
                          args.keep_sunday_weeklies), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
