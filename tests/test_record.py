#!/usr/bin/env python3
"""Tests for the record tool: every verb against a throwaway store.

Run from the repo root:  python3 -m unittest discover tests
RECORD_DIR and the pointer-target env vars point at a temp dir, so no
real house is touched. Timezone is pinned to UTC.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "record" / "record.py"


class TestRecord(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="spark-ignition-record-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = self.tmp / "store"
        transcripts = self.tmp / "transcripts"
        gallery = self.tmp / "gallery"
        transcripts.mkdir(parents=True)
        gallery.mkdir(parents=True)

        # Fake transcript: two messages on 2026-01-15 (UTC), one the day after.
        rows = [
            {"timestamp": "2026-01-15T22:00:00Z", "speaker": "Host",
             "text": "We build the characters tonight."},
            {"timestamp": "2026-01-15T23:30:00Z", "speaker": "Resident",
             "text": "The anchor line everyone quotes later."},
            {"timestamp": "2026-01-16T15:00:00Z", "speaker": "Host",
             "text": "Different day, should not appear."},
        ]
        (transcripts / "game-night.jsonl").write_text(
            "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

        # Fake file target with a heading.
        self.note = self.tmp / "note.md"
        self.note.write_text(
            "# Top\n\nfiller\n\n## Game Night\n\nThe detail list lives here.\n"
            "Second line of the section.\n", encoding="utf-8")

        # Fake gallery item.
        (gallery / "2026-01-15-test-piece.md").write_text(
            "# Test Piece\n\nSummary: a test gallery item.\n", encoding="utf-8")

        # Fake library tool: answers `search <id>` with a claim line.
        libtool = self.tmp / "library.py"
        libtool.write_text(
            "import sys\n"
            "if len(sys.argv) > 2 and sys.argv[1] == 'search':\n"
            "    print(f'questions [{sys.argv[2]}] a fake claim for testing')\n",
            encoding="utf-8")

        self.env = dict(os.environ)
        self.env.update({
            "SPARK_IGNITION_DATA": str(self.tmp / "data"),
            "SPARK_IGNITION_TZ": "UTC",
            "RECORD_DIR": str(self.store),
            "RECORD_TRANSCRIPTS_DIR": str(transcripts),
            "RECORD_GALLERY_DIR": str(gallery),
            "RECORD_LIBRARY_TOOL": str(libtool),
        })

    def run_tool(self, *args, expect=0):
        proc = subprocess.run(
            [sys.executable, str(TOOL), *args],
            capture_output=True, text=True, env=self.env)
        if expect is not None:
            self.assertEqual(
                proc.returncode, expect,
                f"record.py {args}: exit {proc.returncode}\n"
                f"stdout: {proc.stdout}\nstderr: {proc.stderr}")
        return proc

    def test_full_flow(self):
        note = f"file:{self.note}"
        # --- add / get / search ---
        self.run_tool("add", "--kind", "fact", "--gist", "A plain used fact.",
                      "--why", "Facts with walk none ride on the gist.",
                      "--pointer", f"{note}#Game Night", "--walk", "none")
        out = self.run_tool("get", "rec-001").stdout
        self.assertIn("A plain used fact.", out)
        self.assertIn("rec-001", out)

        self.run_tool("add", "--kind", "episode",
                      "--gist", "Game night, played together.",
                      "--why", "Recount from the record, not from summary.",
                      "--pointer", "chat:game-night 2026-01-15",
                      "--pointer", "lib:q-17",
                      "--pointer", "gallery:2026-01-15-test-piece",
                      "--walk", "recount")
        out = self.run_tool("search", "game", "night").stdout
        self.assertIn("rec-002", out)
        out = self.run_tool("search", "nonexistent-term").stdout
        self.assertIn("No records match", out)

        # --- walk resolves each pointer kind ---
        out = self.run_tool("walk", "rec-002").stdout
        self.assertIn("The anchor line everyone quotes later.", out)
        self.assertNotIn("Different day", out)
        self.assertIn("a fake claim for testing", out)
        self.assertIn("a test gallery item", out)
        out = self.run_tool("walk", "rec-001").stdout
        self.assertIn("The detail list lives here.", out)

        # --- malformed pointers refused ---
        bad = ["chat: 2026-01-15", "foo:bar", "chat:game-night 2026-13-40",
               "lib:q17", "url:notaurl", "file:", "gallery:",
               "chat:Game_Night 2026-01-15", "discord:chan 15-01-2026"]
        for addr in bad:
            proc = self.run_tool("add", "--kind", "fact", "--gist", "x",
                                 "--why", "y", "--pointer", addr,
                                 "--walk", "none", expect=None)
            self.assertNotEqual(proc.returncode, 0, f"accepted {addr!r}")
        out = self.run_tool("list").stdout
        self.assertNotIn("rec-003", out)

        # --- candidate flow: propose, not committed, accept converts ---
        self.run_tool("candidate-add", "--kind", "fact",
                      "--gist", "A proposed fact.",
                      "--why", "Extraction proposed it; a resident must shelve it.",
                      "--pointer", note, "--walk", "none",
                      "--source", "extraction-test")
        out = self.run_tool("candidate-list").stdout
        self.assertIn("cand-001", out)
        out = self.run_tool("list").stdout
        self.assertNotIn("A proposed fact.", out)
        self.run_tool("candidate-accept", "cand-001")
        out = self.run_tool("get", "rec-003").stdout
        self.assertIn("A proposed fact.", out)
        out = self.run_tool("candidate-list").stdout
        self.assertNotIn("cand-001", out)

        # --- supersede chain ---
        self.run_tool("add", "--kind", "correction",
                      "--gist", "The fact was corrected.",
                      "--why", "Corrections are new records, never silent edits.",
                      "--pointer", note, "--walk", "quote",
                      "--supersedes", "rec-001")
        out = self.run_tool("list").stdout
        line1 = [ln for ln in out.splitlines() if "rec-001" in ln]
        self.assertTrue(line1 and "superseded" in line1[0])
        out = self.run_tool("get", "rec-004").stdout
        self.assertIn("supersedes: rec-001", out)
        proc = self.run_tool("add", "--kind", "correction", "--gist", "x",
                             "--why", "y", "--pointer", note, "--walk", "quote",
                             "--supersedes", "rec-999", expect=None)
        self.assertNotEqual(proc.returncode, 0)

        # --- validate: clean store passes, duplicate id fails ---
        out = self.run_tool("validate").stdout
        self.assertIn("Record OK", out)
        dup_store = self.tmp / "dup-store"
        dup_store.mkdir()
        recs = (self.store / "records.jsonl").read_text(encoding="utf-8").splitlines()
        (dup_store / "records.jsonl").write_text(
            recs[0] + "\n" + recs[0] + "\n", encoding="utf-8")
        proc = self.run_tool_env(dict(self.env, RECORD_DIR=str(dup_store)),
                                 "validate")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("duplicate id", proc.stdout)

        # --- hot scoring: recency beats age, hot touches weigh less, pins ---
        now = datetime.now(timezone.utc)
        rows = []
        for _ in range(2):  # rec-002: two fresh full-weight touches
            rows.append({"id": "rec-002", "ts": now.isoformat(timespec="seconds"),
                         "via": "walk"})
        for _ in range(2):  # rec-003: two touches 28 days old (two half-lives)
            rows.append({"id": "rec-003",
                         "ts": (now - timedelta(days=28)).isoformat(timespec="seconds"),
                         "via": "walk"})
        for _ in range(4):  # rec-004: four fresh hot-origin touches (0.25 each)
            rows.append({"id": "rec-004", "ts": now.isoformat(timespec="seconds"),
                         "via": "hot"})
        with (self.store / "access.jsonl").open("a", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")
        out = self.run_tool("hot").stdout
        scores = {}
        pinned = set()
        for line in out.splitlines():
            m = re.search(r"\[(rec-\d+)\] score ([\d.]+)", line)
            if m:
                scores[m.group(1)] = float(m.group(2))
                if "pinned" in line:
                    pinned.add(m.group(1))
        # Incidental touches from the steps above: rec-003 took one fresh
        # `get` (1.0) when its acceptance was checked; rec-004 took one
        # fresh `get` (1.0) in the supersede check.
        self.assertGreater(scores.get("rec-002", 0), scores.get("rec-003", 0))
        self.assertTrue(1.4 < scores.get("rec-003", 0) < 1.6,
                        f"rec-003={scores.get('rec-003')}")
        self.assertTrue(1.9 < scores.get("rec-004", 0) < 2.1
                        and scores["rec-004"] < scores["rec-002"],
                        f"rec-004={scores.get('rec-004')}")
        self.assertIn("rec-002", pinned)
        self.run_tool("render-hot")
        preview = (self.store / "hot-preview.md").read_text(encoding="utf-8")
        self.assertIn("rec-002", preview)
        self.assertIn("chat:game-night 2026-01-15", preview)
        self.assertIn("walk: recount", preview)
        self.assertNotIn("Recount from the record", preview)

        # --- people extension: registry, overlay merge, doorway render ---
        (self.store / "people.json").write_text(json.dumps({
            "friend": {"name": "Example Person",
                       "handles": {"discord": "ExampleHandle"}},
        }), encoding="utf-8")
        self.run_tool("tag", "rec-002", "--person", "friend", "--doorway-safe")
        out = self.run_tool("get", "rec-002").stdout
        self.assertIn("person: friend", out)
        self.assertIn("doorway_safe: true", out)
        out = self.run_tool("list").stdout
        line2 = [ln for ln in out.splitlines() if "rec-002" in ln]
        self.assertTrue(line2 and "person: friend" in line2[0]
                        and "doorway-safe" in line2[0])
        out = self.run_tool("get", "rec-003").stdout
        self.assertNotIn("person:", out)

        self.run_tool("tag", "rec-003", "--person", "friend")  # not doorway-safe
        out = self.run_tool("doorway", "friend").stdout
        self.assertIn("Example Person", out)
        self.assertIn("ExampleHandle", out)
        self.assertIn("Game night, played together.", out)
        self.assertNotIn("A proposed fact.", out)
        self.assertIn("1 withheld (not doorway-safe)", out)

        # Later overlay line overrides the earlier one for the same id.
        self.run_tool("tag", "rec-003", "--person", "friend", "--doorway-safe")
        out = self.run_tool("doorway", "friend").stdout
        self.assertIn("A proposed fact.", out)
        self.assertIn("0 withheld (not doorway-safe)", out)

        proc = self.run_tool("doorway", "nobody", expect=None)
        self.assertNotEqual(proc.returncode, 0)
        proc = self.run_tool("tag", "rec-999", "--person", "friend", expect=None)
        self.assertNotEqual(proc.returncode, 0)
        proc = self.run_tool("tag", "rec-002", "--person", "ghost", expect=None)
        self.assertNotEqual(proc.returncode, 0)

        out = self.run_tool("validate").stdout
        self.assertIn("Record OK", out)
        bad_store = self.tmp / "bad-overlay-store"
        bad_store.mkdir()
        (bad_store / "records.jsonl").write_text(
            (self.store / "records.jsonl").read_text(encoding="utf-8"),
            encoding="utf-8")
        (bad_store / "people.json").write_text(
            (self.store / "people.json").read_text(encoding="utf-8"),
            encoding="utf-8")
        (bad_store / "record_tags.jsonl").write_text(
            json.dumps({"id": "rec-999", "person": "friend",
                        "doorway_safe": True,
                        "ts": "2026-01-15T00:00:00+00:00"}) + "\n"
            + json.dumps({"id": "rec-001", "person": "ghost",
                          "doorway_safe": False,
                          "ts": "2026-01-15T00:00:00+00:00"}) + "\n",
            encoding="utf-8")
        proc = self.run_tool_env(dict(self.env, RECORD_DIR=str(bad_store)),
                                 "validate")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("rec-999", proc.stdout)
        self.assertIn("ghost", proc.stdout)

        # --- verify on the temp store resolves clean ---
        out = self.run_tool("verify").stdout
        self.assertIn("0 broken", out)

    def run_tool_env(self, env, *args):
        return subprocess.run(
            [sys.executable, str(TOOL), *args],
            capture_output=True, text=True, env=env)


if __name__ == "__main__":
    unittest.main()
