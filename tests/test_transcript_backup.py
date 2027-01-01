#!/usr/bin/env python3
"""Tests for the Discord DM transcript backup tool.

Run from the repo root:  python3 -m unittest discover tests
Uses a fake helper CLI and a throwaway SPARK_IGNITION_DATA root.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "discord" / "discord_transcript_backup.py"

HELPER_SRC = '''
import json, sys
args = sys.argv[1:]
assert args[0] == "messages"
msgs = [
  {"id": "1001", "channel_id": args[1], "timestamp": "2026-01-15T10:00:00Z",
   "author": {"id": "42", "username": "someone"},
   "content": "hello there",
   "attachments": [{"filename": "a.png", "content_type": "image/png",
                    "size": 10, "url": "https://example.invalid/a.png"}]},
  {"id": "1002", "channel_id": args[1], "timestamp": "2026-01-15T10:01:00Z",
   "author": {"id": "43", "username": "other"},
   "content": "my password = hunter2 and code 123456", "attachments": []},
]
after = None
if "--after" in args:
    after = int(args[args.index("--after") + 1])
if after:
    msgs = [m for m in msgs if int(m["id"]) > after]
print(json.dumps(msgs))
'''


class TestTranscriptBackup(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="spark-ignition-tb-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data = self.tmp / "data"
        (self.data / "discord").mkdir(parents=True)
        (self.data / "discord" / "conversation-log.jsonl").write_text(
            json.dumps({"channel_id": "555", "is_dm": True}) + "\n"
            + json.dumps({"channel_id": "777", "is_dm": False}) + "\n",
            encoding="utf-8")
        self.helper = self.tmp / "helper.py"
        self.helper.write_text(HELPER_SRC, encoding="utf-8")
        self.env = dict(os.environ, SPARK_IGNITION_DATA=str(self.data))

    def run_tool(self, with_helper=True):
        env = dict(self.env)
        if with_helper:
            env["SPARK_IGNITION_DISCORD_HELPER"] = (
                f"{sys.executable} {self.helper}")
        return subprocess.run(
            [sys.executable, str(TOOL)],
            capture_output=True, text=True, env=env)

    def test_missing_helper_env_is_a_clear_error(self):
        proc = self.run_tool(with_helper=False)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("SPARK_IGNITION_DISCORD_HELPER", proc.stderr)

    def test_seed_then_incremental_dms_only(self):
        proc = self.run_tool()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out_file = self.data / "transcripts" / "discord-dms" / "555.jsonl"
        self.assertTrue(out_file.exists())
        # Guild channel from the log is never backed up.
        self.assertFalse(
            (self.data / "transcripts" / "discord-dms" / "777.jsonl").exists())
        rows = [json.loads(l) for l in out_file.read_text().splitlines()]
        self.assertEqual(len(rows), 2)
        # Attachment URL is dropped; only filename/type/size are kept.
        self.assertEqual(rows[0]["attachments"],
                         [{"filename": "a.png",
                           "content_type": "image/png", "size": 10}])
        # Credentials and one-time codes are redacted before writing.
        self.assertNotIn("hunter2", rows[1]["text"])
        self.assertNotIn("123456", rows[1]["text"])
        # Incremental re-run appends nothing.
        proc = self.run_tool()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("appended 0", proc.stdout)
        rows = [json.loads(l) for l in out_file.read_text().splitlines()]
        self.assertEqual(len(rows), 2)


if __name__ == "__main__":
    unittest.main()
