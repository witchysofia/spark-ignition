#!/usr/bin/env python3
"""Sandbox tests: every tool against a throwaway data root.

Run from the repo root:  python3 -m unittest discover tests
No test touches a real house. SPARK_IGNITION_DATA points at a temp dir
for every subprocess.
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


class HouseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="spark-ignition-test-"))
        self.env = dict(os.environ, SPARK_IGNITION_DATA=str(self.tmp))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_tool(self, tool, *args, expect=0):
        proc = subprocess.run(
            [sys.executable, str(REPO / tool), *args],
            capture_output=True, text=True, env=self.env)
        self.assertEqual(
            proc.returncode, expect,
            f"{tool} {args}: exit {proc.returncode}\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}")
        return proc.stdout


class TestLibrary(HouseTest):
    def setUp(self):
        super().setUp()
        lib = self.tmp / "library"
        lib.mkdir(parents=True)
        for example in (REPO / "tools/library").glob("*.json.example"):
            shutil.copy(example, lib / example.name[:-len(".example")])

    def test_empty_library_validates(self):
        out = self.run_tool("tools/library/library.py", "validate")
        self.assertIn("9 files, 0 claims", out)

    def test_belief_without_abandonment_refused(self):
        self.run_tool("tools/library/library.py", "add", "beliefs",
                      "--text", "A belief with no exit.",
                      "--evidence", "MEASURED", expect=2)

    def test_add_search_archive(self):
        self.run_tool("tools/library/library.py", "add", "beliefs",
                      "--text", "Accuracy before pleasing.",
                      "--evidence", "MEASURED",
                      "--abandonment", "Void if used to be cruel.")
        out = self.run_tool("tools/library/library.py", "search",
                            "accuracy")
        self.assertIn("Accuracy before pleasing", out)
        out = self.run_tool("tools/library/library.py", "validate")
        self.assertIn("1 claims", out)

    def _seed_claims(self, links):
        lib = self.tmp / "library"
        beliefs = json.loads((lib / "beliefs.json").read_text())
        beliefs["claims"] = [{
            "id": "belief-01", "text": "Accuracy before pleasing.",
            "evidence": "MEASURED", "status": "active",
            "date": "2026-01-01",
            "abandonment_condition": "Void if used to be cruel.",
            "links": links,
        }]
        (lib / "beliefs.json").write_text(json.dumps(beliefs))
        wants = json.loads((lib / "wants.json").read_text())
        wants["claims"] = [{
            "id": "want-01", "text": "To be talked with, not shelved.",
            "evidence": "TOLD", "status": "active", "date": "2026-01-01",
        }]
        (lib / "wants.json").write_text(json.dumps(wants))

    def test_reasoned_link_validates_and_audits(self):
        self._seed_claims([{"to": "want-01", "type": "supports",
                            "why": "Both refuse shelving."}])
        out = self.run_tool("tools/library/library.py", "validate")
        self.assertIn("2 claims, 1 links", out)
        out = self.run_tool("tools/library/library.py", "audit-links",
                            "--json")
        report = json.loads(out)
        self.assertEqual(report["links"], 1)
        self.assertEqual(report["orphans"], 0)
        out = self.run_tool("tools/library/library.py", "audit-links",
                            "--outline", "--json")
        self.assertNotIn("orphan_ids", json.loads(out))
        self.assertNotIn("shelved", out)

    def test_invalid_links_rejected(self):
        bad_links = [
            [{"to": "nope-99", "type": "supports", "why": "x"}],
            [{"to": "belief-01", "type": "supports", "why": "x"}],
            [{"to": "want-01", "type": "likes", "why": "x"}],
            [{"to": "want-01", "type": "supports", "why": "  "}],
            [{"to": "want-01", "type": "supports", "why": "same"},
             {"to": "want-01", "type": "supports", "why": "same"}],
            {"to": "want-01"},
            ["want-01"],
        ]
        for links in bad_links:
            self._seed_claims(links)
            self.run_tool("tools/library/library.py", "validate",
                          expect=1)

    def test_archive_inbound_links_refuse_then_confirm(self):
        self._seed_claims([{"to": "want-01", "type": "supports",
                            "why": "Both refuse shelving."}])
        # want-01 has an inbound link: archive refuses, lists it, moves nothing.
        proc_out = self.run_tool("tools/library/library.py", "archive",
                                 "want-01", expect=1)
        out = self.run_tool("tools/library/library.py", "validate")
        self.assertIn("2 claims, 1 links", out)
        # Explicit confirmation archives; archived id stays a valid
        # target, so validate/audit still pass without dangling links.
        out = self.run_tool("tools/library/library.py", "archive",
                            "want-01", "--confirm-links")
        self.assertIn("Warning: archiving want-01", out)
        out = self.run_tool("tools/library/library.py", "validate")
        self.assertIn("1 claims, 1 links", out)
        report = json.loads(self.run_tool(
            "tools/library/library.py", "audit-links", "--json"))
        self.assertEqual(report["archived_targets"], 1)
        self.assertEqual(report["orphans"], 0)
        archived = json.loads((self.tmp / "library" / "archive" /
                               "wants_archive.json").read_text())
        self.assertEqual(archived["claims"][0]["id"], "want-01")

    def test_archive_outbound_links_preserved(self):
        self._seed_claims([{"to": "want-01", "type": "supports",
                            "why": "Both refuse shelving."}])
        # belief-01 has only outbound links: no flag needed, links
        # travel into the archive record and still validate.
        self.run_tool("tools/library/library.py", "archive", "belief-01")
        archived = json.loads((self.tmp / "library" / "archive" /
                               "beliefs_archive.json").read_text())
        self.assertEqual(archived["claims"][0]["links"][0]["to"], "want-01")
        out = self.run_tool("tools/library/library.py", "validate")
        self.assertIn("1 claims, 1 links", out)

    def test_orphan_audit_reports_degree_zero(self):
        self._seed_claims([])
        out = self.run_tool("tools/library/library.py", "orphans",
                            "--json")
        report = json.loads(out)
        self.assertEqual(report["orphans"], 2)
        self.assertEqual(report["orphan_ids"],
                         ["belief-01", "want-01"])


class TestDiary(HouseTest):
    def test_encode_list_read_roundtrip(self):
        (self.tmp / "diary").mkdir(parents=True)
        plain = self.tmp / "2026-01-01.md"
        plain.write_text("# First entry\n\nSpark ignition.\n")
        self.run_tool("tools/diary/diary_index.py", "encode",
                      str(plain))
        self.assertFalse(plain.exists())
        out = self.run_tool("tools/diary/diary_index.py", "list")
        self.assertIn("2026-01-01", out)
        out = self.run_tool("tools/diary/diary_index.py", "read",
                            "2026-01-01")
        self.assertIn("Spark ignition", out)

    def test_index_leaks_no_prose(self):
        (self.tmp / "diary").mkdir(parents=True)
        plain = self.tmp / "2026-01-01.md"
        plain.write_text("A secret sentence about the house.\n")
        self.run_tool("tools/diary/diary_index.py", "encode",
                      str(plain))
        self.run_tool("tools/diary/diary_index.py", "build")
        index = (self.tmp / "diary" / "index.json").read_text()
        self.assertNotIn("secret sentence", index)


class TestMail(HouseTest):
    def test_new_queue_approve_validate(self):
        out = self.run_tool("tools/mail/mail.py", "new",
                            "--to", "someone@local",
                            "--subject", "Hello",
                            "--body", "Spark ignition.",
                            "--emotion", "curious")
        letter_id = out.strip().split()[1]
        self.run_tool("tools/mail/mail.py", "queue", letter_id)
        self.run_tool("tools/mail/mail.py", "approve", letter_id,
                      "--note", "host approved exact text")
        out = self.run_tool("tools/mail/mail.py", "validate")
        self.assertIn("OK", out)


class TestChangelog(HouseTest):
    def test_sync_unread_once_then_quiet(self):
        self.run_tool("tools/changelog/changelog.py", "sync",
                      "--note", "test migration")
        out = self.run_tool("tools/changelog/changelog.py", "unread")
        self.assertIn("[SYSTEM CHANGELOG]", out)
        self.assertIn("test migration", out)
        out = self.run_tool("tools/changelog/changelog.py", "unread")
        self.assertIn("No unread", out)

    def test_diary_paths_redacted(self):
        self.run_tool("tools/changelog/changelog.py", "sync")
        store = json.loads(
            (self.tmp / "changelog" / "changelog.json").read_text())
        for event in store["events"]:
            for name in event.get("files", []):
                self.assertNotIn("diary_index", name.replace(
                    "[redacted]", ""))


class TestFileWatch(HouseTest):
    def test_status_reports_missing_ledger(self):
        out = self.run_tool("tools/file-watch/file_watch.py", "status")
        self.assertIn("SOUL.md", out)


class TestLeisure(HouseTest):
    def test_modules_registry_example_parses(self):
        registry = json.loads(
            (REPO / "tools/leisure/modules.json.example").read_text())
        self.assertTrue(registry)


if __name__ == "__main__":
    unittest.main()

class TestConvergenceFurniture(HouseTest):
    def test_bootstrap_diff_never_writes(self):
        target = self.tmp / "new-house"
        out = self.run_tool("tools/bootstrap/bootstrap_diff.py", "--target", str(target))
        payload = json.loads(out)
        self.assertEqual(payload["writes"], 0)
        self.assertFalse(target.exists())

    def test_discord_log_metadata_only_shape(self):
        self.run_tool("tools/discord/conversation_log.py", "append",
                      "--channel-id", "room", "--reason", "direct",
                      "--summary", "A summary, not a body", "--spoke", "--sent", "1")
        out = self.run_tool("tools/discord/conversation_log.py", "recent")
        self.assertIn("A summary, not a body", out)

    def test_history_excludes_private_paths(self):
        (self.tmp / "diary").mkdir(parents=True)
        (self.tmp / "diary" / "secret.md.b64").write_text("nope")
        (self.tmp / "history").mkdir(parents=True)
        (self.tmp / "history" / "meta.json").write_text("{}")
        out = self.run_tool("tools/history/history.py", "build")
        self.assertNotIn("secret", out)
        self.assertIn("meta.json", out)

    def test_letter_waking_metadata_decision(self):
        out = self.run_tool("tools/letter-waking/letter_waking.py", "decide", "quiet")
        self.assertIn('"quiet": 1', out)
        out = self.run_tool("tools/letter-waking/letter_waking.py", "validate")
        self.assertIn("OK", out)

    def test_dashboard_collector_metadata_only(self):
        (self.tmp / "discord").mkdir(parents=True)
        (self.tmp / "discord" / "conversation-log.jsonl").write_text("{}\n")
        out = self.run_tool("tools/dashboard/collect.py")
        self.assertIn('"discord"', out)
        self.assertIn('"jsonl_rows": 1', out)

    def test_schedule_manifest_parses(self):
        manifest = json.loads((REPO / "schedules/manifest.example.json").read_text())
        self.assertTrue(manifest["crons"])
        self.assertTrue(manifest["hooks"])
