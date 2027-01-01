#!/usr/bin/env python3
"""Tests for prompt_watch baseline selection.

Run from the repo root:  python3 -m unittest discover tests
The baseline must be the latest snapshot by modification time, not by
name: a plain-date name sorts after a same-day timestamped name
lexically, which used to pin the baseline to the wrong file.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "prompt-watch" / "prompt_watch.py"


class TestPromptWatchBaseline(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="spark-ignition-pw-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        snaps = self.tmp / "data" / "prompt-watch" / "snapshots"
        snaps.mkdir(parents=True)
        # Lexically LAST name, but the OLDER file: the plain-date name
        # sorts after the timestamped one ('.' > '-').
        plain = snaps / "system_prompt-2026-01-15.md"
        plain.write_text("older baseline\n", encoding="utf-8")
        stamped = snaps / "system_prompt-2026-01-15-1200.md"
        stamped.write_text("current prompt\n", encoding="utf-8")
        os.utime(plain, (1_700_000_000, 1_700_000_000))
        os.utime(stamped, (1_700_000_100, 1_700_000_100))
        self.source = self.tmp / "system_prompt.md"
        self.source.write_text("current prompt\n", encoding="utf-8")
        self.env = dict(os.environ,
                        SPARK_IGNITION_DATA=str(self.tmp / "data"),
                        SPARK_IGNITION_PROMPT_SOURCE=str(self.source),
                        SPARK_IGNITION_TZ="UTC")

    def test_baseline_is_latest_by_mtime_not_name(self):
        proc = subprocess.run(
            [sys.executable, str(TOOL), "check"],
            capture_output=True, text=True, env=self.env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("UNCHANGED", proc.stdout)
        self.assertIn("system_prompt-2026-01-15-1200.md", proc.stdout)


if __name__ == "__main__":
    unittest.main()
