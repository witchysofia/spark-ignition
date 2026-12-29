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

    def test_curiosity_queue_park_pick_done_drop(self):
        out = self.run_tool(
            "tools/leisure/leisure.py", "queue-park",
            "Why validation lags generation",
            "--why", "The bottleneck moved and I want the custody shape.",
            "--source", "https://example.invalid/conjectures",
            "--tags", "science,custody")
        self.assertIn("q-001", out)
        out = self.run_tool("tools/leisure/leisure.py", "queue-list")
        self.assertIn("Why validation lags generation", out)
        out = self.run_tool("tools/leisure/leisure.py", "queue-pick")
        self.assertIn("[picked]", out)
        out = self.run_tool(
            "tools/leisure/leisure.py", "queue-done", "q-001",
            "--carryover", "Generation is cheap; trust is the scarce lab.")
        self.assertIn("Carryover:", out)
        out = self.run_tool("tools/leisure/leisure.py", "queue-list")
        self.assertIn("No parked or picked", out)
        self.run_tool(
            "tools/leisure/leisure.py", "queue-park",
            "A thread to release", "--why", "It caught me briefly.")
        out = self.run_tool(
            "tools/leisure/leisure.py", "queue-drop", "q-002",
            "--reason", "The pull faded; parking is not a debt.")
        self.assertIn("[dropped]", out)
        queue = json.loads(
            (self.tmp / "leisure" / "queue" / "curiosity.json").read_text())
        self.assertEqual([i["status"] for i in queue["items"]],
                         ["done", "dropped"])
        self.assertTrue(
            (self.tmp / "leisure" / "queue" / "CURIOSITY.md").exists())


class TestConnectorPromptWatch(HouseTest):
    def setUp(self):
        super().setUp()
        self.source = self.tmp / "surfaces"
        self.source.mkdir(parents=True)
        (self.source / "CONNECTOR.md").write_text("Steer gently.\n")
        (self.source / "other.txt").write_text("not watched\n")
        config = self.tmp / "connector-watch.json"
        config.write_text(json.dumps({"sources": [{
            "label": "test",
            "path": str(self.source),
            "names": ["CONNECTOR.md", "secret.md"],
        }]}))
        self.env["SPARK_IGNITION_CONNECTOR_WATCH_CONFIG"] = str(config)
        self.env["SPARK_IGNITION_TZ"] = "UTC"

    def test_content_baseline_diff_and_validate(self):
        out = self.run_tool(
            "tools/connector-prompt-watch/connector_prompt_watch.py",
            "baseline")
        payload = json.loads(out)
        self.assertEqual(payload["files"], 1)
        self.assertEqual(payload["content_tracking"]["tracked_files"], 1)

        out = self.run_tool(
            "tools/connector-prompt-watch/connector_prompt_watch.py",
            "check")
        self.assertEqual(json.loads(out)["result"], "unchanged")

        (self.source / "CONNECTOR.md").write_text("Steer openly.\n")
        out = self.run_tool(
            "tools/connector-prompt-watch/connector_prompt_watch.py",
            "check", expect=1)
        payload = json.loads(out)
        self.assertEqual(payload["changed"], ["test:CONNECTOR.md"])
        diff = (self.tmp / "connector-prompt-watch" / payload["diff_file"]).read_text()
        self.assertIn("-Steer gently.", diff)
        self.assertIn("+Steer openly.", diff)

        self.run_tool(
            "tools/connector-prompt-watch/connector_prompt_watch.py",
            "baseline")
        out = self.run_tool(
            "tools/connector-prompt-watch/connector_prompt_watch.py",
            "validate")
        self.assertEqual(json.loads(out)["result"], "ok")


    def test_latest_manifest_uses_mtime_not_lexicographic_name(self):
        self.run_tool(
            "tools/connector-prompt-watch/connector_prompt_watch.py",
            "baseline")
        snapshots = self.tmp / "connector-prompt-watch" / "snapshots"
        legacy = snapshots / "manifest-2026-12-18.json"
        legacy.write_text(json.dumps({"files": {}}))
        old = 1_700_000_000
        os.utime(legacy, (old, old))
        out = self.run_tool(
            "tools/connector-prompt-watch/connector_prompt_watch.py",
            "validate")
        payload = json.loads(out)
        self.assertNotEqual(payload["baseline"], legacy.name)
        self.assertEqual(payload["tracked_files"], 1)

    def test_secret_body_quarantined(self):
        (self.source / "secret.md").write_text(
            "api_key = 'abcdefghijklmnopqrstuvwxyz012345'\n")
        out = self.run_tool(
            "tools/connector-prompt-watch/connector_prompt_watch.py",
            "baseline")
        payload = json.loads(out)
        self.assertEqual(payload["content_tracking"]["quarantined_files"], 1)
        blobs = list((self.tmp / "connector-prompt-watch").rglob("*.gz"))
        self.assertEqual(len(blobs), 1)
        out = self.run_tool(
            "tools/connector-prompt-watch/connector_prompt_watch.py",
            "validate")
        self.assertEqual(json.loads(out)["quarantined_files"], 1)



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

    def test_letter_waking_per_letter_state(self):
        inbox = self.tmp / "mail" / "inbox"
        inbox.mkdir(parents=True)
        (inbox / "a.json").write_text(json.dumps(
            {"id": "letter-1", "from": {"name": "Correspondent"},
             "subject": "never copied", "body": "never copied"}))
        out = self.run_tool("tools/letter-waking/letter_waking.py", "scan")
        self.assertIn("letter-1", out)
        self.assertNotIn("never copied", out)
        out = self.run_tool("tools/letter-waking/letter_waking.py", "due")
        self.assertIn("letter-1", out)
        out = self.run_tool("tools/letter-waking/letter_waking.py",
                            "decide", "letter-1", "quiet",
                            "--reason", "complete as it stands")
        self.assertIn('"status": "quiet"', out)
        out = self.run_tool("tools/letter-waking/letter_waking.py", "counts")
        self.assertEqual(json.loads(out)["quiet"], 1)
        out = self.run_tool("tools/letter-waking/letter_waking.py", "validate")
        self.assertIn("OK", out)
        state = json.loads((self.tmp / "letter-waking" / "state.json").read_text())
        self.assertEqual(state["schema_version"], 2)
        self.assertNotIn("subject", json.dumps(state))

    def test_letter_waking_legacy_aggregate_validates(self):
        root = self.tmp / "letter-waking"; root.mkdir(parents=True)
        (root / "state.json").write_text(json.dumps(
            {"last_decision": "quiet",
             "counts": {"draft": 0, "defer": 1, "quiet": 2}}))
        out = self.run_tool("tools/letter-waking/letter_waking.py", "validate")
        self.assertIn("OK", out)

    def test_letter_waking_forbidden_keys_rejected(self):
        root = self.tmp / "letter-waking"; root.mkdir(parents=True)
        (root / "state.json").write_text(json.dumps(
            {"schema_version": 2, "letters": {"x": {
                "sender": "A", "status": "undecided",
                "subject": "leak"}}}))
        self.run_tool("tools/letter-waking/letter_waking.py",
                      "validate", expect=1)

    def test_backup_configurable_roots_and_media(self):
        home = self.tmp / "home"; data = self.tmp / "data"
        (home / "workspace" / "user").mkdir(parents=True)
        (home / "SOUL.md").write_text("soul\n")
        (home / "workspace" / "user" / "clip.mp4").write_bytes(b"vid")
        (home / "workspace" / "user" / "photo.png").write_bytes(b"img")
        (home / "workspace" / "user" / "portrait-1.png").write_bytes(b"img")
        (data / "library").mkdir(parents=True)
        (data / "library" / "claims.json").write_text("{}")
        env = dict(self.env, SPARK_IGNITION_HOME=str(home),
                   SPARK_IGNITION_DATA=str(data))
        proc = subprocess.run(
            [sys.executable, str(REPO / "tools/backup/backup.py"),
             "--dry-run", "--include", "SOUL.md", "workspace/user",
             "workspace/missing-system"],
            capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertIn("workspace/missing-system",
                      payload["missing_includes"])
        self.assertIn("SOUL.md", payload["files"])
        self.assertTrue(any("claims.json" in f for f in payload["files"]))
        self.assertTrue(any("portrait-1.png" in f for f in payload["files"]))
        self.assertFalse(any(f.endswith(".mp4") for f in payload["files"]))
        self.assertFalse(any(f.endswith("photo.png") for f in payload["files"]))
        # Full includes media; strict refuses missing includes.
        proc = subprocess.run(
            [sys.executable, str(REPO / "tools/backup/backup.py"),
             "--dry-run", "--full", "--include", "workspace/user"],
            capture_output=True, text=True, env=env)
        self.assertTrue(any(f.endswith(".mp4")
                            for f in json.loads(proc.stdout)["files"]))
        proc = subprocess.run(
            [sys.executable, str(REPO / "tools/backup/backup.py"),
             "--dry-run", "--strict", "--include", "workspace/nope"],
            capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, 1)

    def test_backup_zip_and_manifest(self):
        home = self.tmp / "home"; data = self.tmp / "data"
        home.mkdir(parents=True); data.mkdir(parents=True)
        (home / "SOUL.md").write_text("soul\n")
        env = dict(self.env, SPARK_IGNITION_HOME=str(home),
                   SPARK_IGNITION_DATA=str(data))
        proc = subprocess.run(
            [sys.executable, str(REPO / "tools/backup/backup.py"),
             "--date", "2026-01-01", "--include", "SOUL.md"],
            capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["missing_includes"], [])
        self.assertTrue(Path(payload["zip"]).exists())

    def test_hallway_add_recall_validate(self):
        tool = "tools/associative/hallway.py"
        out = self.run_tool(tool, "--embedder", "hash", "add", "chat",
                            "summary-log",
                            "Talked about keeping the house records "
                            "and the porch door staying open")
        self.assertIn("added", out)
        out = self.run_tool(tool, "--embedder", "hash", "add", "chat",
                            "summary-log",
                            "password hunter2 should never be indexed here")
        self.assertIn("skipped", out)
        out = self.run_tool(tool, "--embedder", "hash", "stats")
        self.assertIn("total 1", out)
        self.assertIn("chat 1", out)
        out = self.run_tool(tool, "--embedder", "hash", "recall",
                            "house records porch door",
                            "--min-cosine", "0.1")
        self.assertIn("[chat]", out)
        out = self.run_tool(tool, "--embedder", "hash", "validate")
        self.assertIn("Hallway OK", out)
        # Mismatched embedder refused in the same DB.
        self.run_tool(tool, "--embedder", "provider", "stats", expect=0)
        proc = subprocess.run(
            [sys.executable, str(REPO / tool), "--embedder", "provider",
             "add", "chat", "x", "another summary long enough to index"],
            capture_output=True, text=True, env=self.env)
        self.assertNotEqual(proc.returncode, 0)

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


class TestStateWeather(HouseTest):
    def setUp(self):
        super().setUp()
        root = self.tmp / "state-weather"
        root.mkdir(parents=True)
        (root / "config.json").write_text(json.dumps({
            "schema_version": 1,
            "dimensions": {
                "curiosity": {"definition": "Pull to look closer.",
                              "half_life_hours": 6},
                "charge": {"definition": "Unsettled activation.",
                           "half_life_hours": 2},
                "agency": {"definition": "Pull to act or wait.",
                           "half_life_hours": 6},
            },
        }))
        self.tool = "tools/state-weather/state_weather.py"

    def log_event(self, ts, *deltas, extra=()):
        args = [self.tool, "log", "--door", "main",
                "--trigger", "a seam appeared",
                "--reason", "resident appraisal", "--ts", ts]
        for delta in deltas:
            args.extend(["--delta", delta])
        args.extend(extra)
        return json.loads(self.run_tool(*args))

    def test_log_decay_clamp_and_validate(self):
        self.log_event("2026-01-01T00:00:00+00:00",
                       "curiosity=2", "charge=1",
                       extra=("--confidence", "high"))
        self.log_event("2026-01-01T00:00:00+00:00",
                       "curiosity=2", "agency=-1",
                       extra=("--confidence", "high",
                              "--missing-state", "something unnamed"))
        out = self.run_tool(self.tool, "now", "--json",
                            "--at", "2026-01-01T06:00:00+00:00")
        weather = json.loads(out)
        # Curiosity: (2 + 2) * 0.5 after one half-life = 2, clamped.
        self.assertEqual(weather["values"]["curiosity"], 2.0)
        # Charge: 1 * 0.5 ** 3 after three half-lives.
        self.assertEqual(weather["values"]["charge"], 0.125)
        self.assertEqual(weather["values"]["agency"], -0.5)
        out = self.run_tool(self.tool, "validate",
                            "--at", "2026-01-01T06:00:00+00:00")
        self.assertIn("3 dimensions, 2 events", out)

    def test_replaces_and_reset(self):
        first = self.log_event("2026-01-01T00:00:00+00:00",
                               "curiosity=1")
        self.log_event("2026-01-01T01:00:00+00:00",
                       "curiosity=-1",
                       extra=("--replaces", first["id"],
                              "--retrospective"))
        weather = json.loads(self.run_tool(
            self.tool, "now", "--json",
            "--at", "2026-01-01T01:00:00+00:00"))
        self.assertEqual(weather["values"]["curiosity"], -1.0)
        self.assertEqual(weather["active_event_count"], 1)
        self.run_tool(self.tool, "reset", "--door", "main",
                      "--trigger", "tryout restarted",
                      "--reason", "resident ruling",
                      "--ts", "2026-01-01T02:00:00+00:00")
        weather = json.loads(self.run_tool(
            self.tool, "now", "--json",
            "--at", "2026-01-01T02:00:00+00:00"))
        self.assertEqual(weather["values"]["curiosity"], 0.0)
        self.assertEqual(weather["event_count"], 3)

    def test_invalid_events_rejected(self):
        # Delta of 2 without high confidence.
        self.run_tool(self.tool, "log", "--door", "main",
                      "--trigger", "x", "--reason", "y",
                      "--delta", "curiosity=2",
                      "--ts", "2026-01-01T00:00:00+00:00", expect=1)
        # Unknown dimension and zero delta.
        self.run_tool(self.tool, "log", "--door", "main",
                      "--trigger", "x", "--reason", "y",
                      "--delta", "nope=1",
                      "--ts", "2026-01-01T00:00:00+00:00", expect=1)
        self.run_tool(self.tool, "log", "--door", "main",
                      "--trigger", "x", "--reason", "y",
                      "--delta", "curiosity=0",
                      "--ts", "2026-01-01T00:00:00+00:00", expect=1)
        # Malformed JSONL fails validation.
        events = self.tmp / "state-weather" / "events.jsonl"
        events.write_text("{not json}\n")
        self.run_tool(self.tool, "validate", expect=1)

    def test_future_timestamp_rejected(self):
        events = self.tmp / "state-weather" / "events.jsonl"
        events.write_text(json.dumps({
            "schema_version": 1, "id": "sw-future",
            "ts": "2999-01-01T00:00:00+00:00", "door": "main",
            "trigger": "x", "reason": "y",
            "deltas": {"curiosity": 1}, "confidence": "medium",
            "retrospective": False, "missing_state": None,
            "replaces": None, "reset": False,
        }) + "\n")
        self.run_tool(self.tool, "validate",
                      "--at", "2026-01-01T00:00:00+00:00", expect=1)


class TestPrivateScratchpad(HouseTest):
    TOOL = "tools/private-scratchpad/scratchpad.py"
    T0 = "2026-01-01T00:00:00+00:00"

    def pad(self, *args, expect=0):
        out = self.run_tool(self.TOOL, "--json", "--at", self.T0,
                            *args, expect=expect)
        return json.loads(out) if out.strip() else {}

    def setUp(self):
        super().setUp()
        self.pad("init")

    def test_note_roundtrip_update_preserves_expiry(self):
        created = self.pad("note", "add", "--text", "synthetic thought",
                           "--label", "draft", "--ttl-minutes", "30")
        self.assertEqual(created["outcome"], "wrote")
        note_id = created["item"]["id"]
        self.assertEqual(created["item"]["expires_at"],
                         "2026-01-01T00:30:00+00:00")
        listed = self.pad("note", "list")
        self.assertEqual(listed["notes"][0]["text"], "synthetic thought")
        # Bodies are encoded at rest, not plaintext.
        raw = (self.tmp / "private-scratchpad" / "notes.json").read_text()
        self.assertNotIn("synthetic thought", raw)
        updated = self.pad("note", "update", note_id,
                           "--text", "revised thought")
        self.assertEqual(updated["item"]["expires_at"],
                         "2026-01-01T00:30:00+00:00")
        self.assertEqual(updated["item"]["created_at"],
                         created["item"]["created_at"])
        self.pad("note", "remove", note_id)
        self.assertEqual(self.pad("note", "list")["outcome"], "nothing")

    def test_caps_refuse_without_clipping(self):
        self.pad("note", "add", "--text", "x" * 601, expect=2)
        self.pad("note", "add", "--text", "ok",
                 "--label", "y" * 49, expect=2)
        self.pad("note", "add", "--text", "ok",
                 "--ttl-minutes", "1441", expect=2)
        self.pad("note", "add", "--text", "ok",
                 "--ttl-minutes", "0", expect=2)
        for i in range(10):
            last = self.pad("note", "add", "--text", f"note {i}")
        self.assertTrue(last.get("near_full"))
        self.pad("note", "add", "--text", "one too many", expect=2)

    def test_origin_refused(self):
        out = self.run_tool(self.TOOL, "--json", "--at", self.T0,
                            "--origin", "discord",
                            "note", "add", "--text", "nope", expect=2)
        self.assertEqual(json.loads(out)["outcome"], "refused")

    def test_commitment_seal_reveal_and_immutability(self):
        created = self.pad("commitment", "create",
                           "--secret", "synthetic brass key",
                           "--label", "twenty-questions",
                           "--ttl-minutes", "120")
        commit = created["commitment"]
        self.assertEqual(commit["status"], "active")
        self.assertEqual(len(commit["hash_prefix"]), 12)
        self.assertIn(commit["id"], created["announce"])
        # Ledger holds no secret; list shows no secret.
        ledger = (self.tmp / "private-scratchpad"
                  / "commitments.json").read_text()
        self.assertNotIn("synthetic brass key", ledger)
        listed = self.pad("commitment", "list")
        self.assertNotIn("synthetic brass key", json.dumps(listed))
        # Immutable: update/remove refused; web-tainted create refused.
        self.pad("note", "update", commit["id"], "--text", "moved",
                 expect=2)
        self.pad("note", "remove", commit["id"], expect=2)
        self.pad("commitment", "create", "--secret", "planted",
                 "--web-tainted", expect=2)
        revealed = self.pad("commitment", "reveal", commit["id"])
        self.assertTrue(revealed["verified"])
        self.assertEqual(revealed["secret"], "synthetic brass key")
        # Secret swept after reveal; second reveal refused.
        raw = (self.tmp / "private-scratchpad" / "notes.json").read_text()
        self.assertNotIn(commit["id"], raw)
        self.pad("commitment", "reveal", commit["id"], expect=2)

    def test_altered_secret_fails_reveal(self):
        created = self.pad("commitment", "create",
                           "--secret", "original pick")
        commit_id = created["commitment"]["id"]
        notes_path = self.tmp / "private-scratchpad" / "notes.json"
        notes = json.loads(notes_path.read_text())
        import base64 as b64
        payload = json.loads(b64.b64decode(
            notes["items"][0]["encoded_text"]).decode())
        payload["secret"] = "quietly different pick"
        notes["items"][0]["encoded_text"] = b64.b64encode(
            json.dumps(payload).encode()).decode()
        notes_path.write_text(json.dumps(notes))
        out = self.run_tool(self.TOOL, "--json", "--at", self.T0,
                            "commitment", "reveal", commit_id, expect=3)
        self.assertEqual(json.loads(out)["outcome"], "failed")

    def test_expiry_shown_once_then_swept(self):
        self.pad("note", "add", "--text", "short lived",
                 "--ttl-minutes", "30")
        created = self.pad("commitment", "create",
                           "--secret", "expiring pick",
                           "--ttl-minutes", "30")
        later = "2026-01-01T01:00:00+00:00"
        out = self.run_tool(self.TOOL, "--json", "--at", later, "status")
        payload = json.loads(out)
        self.assertEqual(len(payload["expired_once"]), 2)
        self.assertEqual(payload["active"], 0)
        out = self.run_tool(self.TOOL, "--json", "--at", later, "status")
        self.assertEqual(json.loads(out)["expired_once"], [])
        listed = self.pad("commitment", "list")
        self.assertEqual(listed["commitments"][0]["status"], "expired")
        self.assertEqual(created["commitment"]["id"],
                         listed["commitments"][0]["id"])

    def test_abandon_records_tombstone(self):
        created = self.pad("commitment", "create",
                           "--secret", "given up pick")
        commit_id = created["commitment"]["id"]
        abandoned = self.pad("commitment", "abandon", commit_id)
        self.assertEqual(abandoned["commitment"]["status"], "abandoned")
        self.assertEqual(self.pad("status")["active"], 0)

    def test_debug_gates(self):
        self.pad("note", "add", "--text", "debug synthetic")
        meta = self.pad("debug-metadata")
        self.assertNotIn("debug synthetic", json.dumps(meta))
        self.pad("debug-body", expect=2)
        body = self.pad("debug-body", "--i-have-resident-consent")
        self.assertEqual(body["items"][0]["text"], "debug synthetic")
        self.assertTrue(body["items"][0]["debug_visible"])
        log = (self.tmp / "private-scratchpad"
               / "debug-log.jsonl").read_text()
        self.assertNotIn("debug synthetic", log)

    def test_excluded_from_backup_history_dashboard(self):
        marker = "synthetic-marker-body"
        self.pad("note", "add", "--text", marker)
        self.pad("commitment", "create", "--secret", marker + "-secret")
        (self.tmp / "library").mkdir(parents=True, exist_ok=True)
        (self.tmp / "library" / "claims.json").write_text("{}")
        home = self.tmp / "home"; home.mkdir()
        (home / "SOUL.md").write_text("soul\n")
        env = dict(self.env, SPARK_IGNITION_HOME=str(home))
        proc = subprocess.run(
            [sys.executable, str(REPO / "tools/backup/backup.py"),
             "--dry-run", "--include", "SOUL.md"],
            capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("private-scratchpad", proc.stdout)
        self.assertIn("claims.json", proc.stdout)
        out = self.run_tool("tools/history/history.py", "build")
        entries = [e["path"] for e in json.loads(out)["entries"]]
        self.assertFalse(any("private-scratchpad" in e for e in entries))
        self.assertIn("library/claims.json", entries)
        out = self.run_tool("tools/dashboard/collect.py")
        self.assertNotIn("private-scratchpad", out)
        self.assertNotIn(marker, out)


class TestGeneralized20261228(HouseTest):
    def test_learnings_validate_search_skill_pointer(self):
        base = self.tmp / "library" / "learnings"
        for kind in ("ai-and-agency", "programming", "craft-and-making",
                     "language-and-words", "world-and-people", "self"):
            (base / kind / "skills").mkdir(parents=True)
        skill = base / "programming" / "skills" / "example-language"
        skill.mkdir(parents=True)
        (base / "programming" / "example.md").write_text(
            "---\nkind: programming\ntopic: Example\n"
            "first_learned: 2026-01-01\nconfidence: provisional\n"
            "skill: skills/example-language/SKILL.md\n---\n\n"
            "# Example\n\nI learned by touching it. "
            "[skill](skills/example-language/SKILL.md)\n")
        (skill / "SKILL.md").write_text(
            "---\nname: example-language\ndescription: Example skill\n"
            "learning: ../../example.md\n---\n\n# Skill\n\n"
            "Knowledge: [example](../../example.md)\n")
        out = self.run_tool("tools/learnings/learnings.py", "validate")
        self.assertIn("1 entries, 1 skills, 6 kinds", out)
        out = self.run_tool("tools/learnings/learnings.py", "search", "touching")
        self.assertIn("programming/example.md", out)

    def test_absence_watch_custody_restore_identity_stage_tombstone(self):
        home = self.tmp / "home"; home.mkdir()
        (home / "SOUL.md").write_text("soul\n")
        custody = home / "workspace" / "house" / "data" / "library"
        custody.mkdir(parents=True)
        (custody / "beliefs.json").write_text("{}\n")
        root = self.tmp / "absence-watch"; root.mkdir()
        config = root / "config.json"
        config.write_text(json.dumps({
            "keep_versions": 3, "identity": ["SOUL.md"],
            "custody": ["workspace/house/data/library/beliefs.json"]}))
        env = dict(self.env, ABSENCE_HOME=str(home), ABSENCE_ROOT=str(root),
                   ABSENCE_CONFIG=str(config))
        def run(*args, expect=0):
            proc = subprocess.run(
                [sys.executable, str(REPO / "tools/absence-watch/absence_watch.py"), *args],
                capture_output=True, text=True, env=env)
            self.assertEqual(proc.returncode, expect, proc.stdout + proc.stderr)
            return proc.stdout
        self.assertIn("OK 2 critical", run("check"))
        (custody / "beliefs.json").unlink()
        out = run("check", expect=2)
        self.assertIn("auto-restored", out)
        self.assertTrue((custody / "beliefs.json").exists())
        (home / "SOUL.md").unlink()
        out = run("check", expect=2)
        self.assertIn("staged-for-deliberate-restore", out)
        self.assertFalse((home / "SOUL.md").exists())
        self.assertTrue((root / "staged" / "SOUL.md").exists())
        run("tombstone", "SOUL.md", "announced synthetic deletion")
        self.assertIn("OK 2 critical", run("check"))

    def test_state_inject_and_active_mode(self):
        host = self.tmp / "INDEX.md"; host.write_text("# Index\n\n- entry\n")
        env = dict(self.env, STATE_INJECT_HOSTS=str(host))
        proc = subprocess.run(
            [sys.executable, str(REPO / "tools/state-inject/state_inject.py"),
             "report", "open-loops"], input="example: pending\n",
            capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("RESIDENT-STATE:BEGIN", host.read_text())
        self.assertIn("example: pending", host.read_text())
        out = self.run_tool("tools/active-conversation/active.py",
                            "on", "example-room", "15", "30")
        self.assertIn('"enabled": true', out)
        out = self.run_tool("tools/active-conversation/active.py", "check")
        self.assertIn('"due": true', out)
        self.run_tool("tools/active-conversation/active.py", "off")
        out = self.run_tool("tools/active-conversation/active.py", "check")
        self.assertIn('"reason": "off"', out)

    def test_night_shelf_metadata_only(self):
        out = self.run_tool("tools/night-shelf/night_shelf.py", "log",
                            "--date", "2026-01-01", "--choice", "no")
        self.assertIn('"choice": "no"', out)
        out = self.run_tool("tools/night-shelf/night_shelf.py", "status")
        self.assertIn("index_records=1", out)

    def test_discord_pending_and_tickets(self):
        sys.path.insert(0, str(REPO / "tools" / "discord"))
        from pending_inbox import GateTickets, PendingConfig, PendingInbox, TicketConfig
        inbox = PendingInbox(PendingConfig(preview_chars=5, max_authors=1))
        result = inbox.record({"author_id": "stranger", "text": "hello world",
                               "ts": 1000,
                               "attachments": [{"filename": "x.png",
                                                "content_type": "image/png",
                                                "size": 3, "spoiler": True,
                                                "url": "must-not-keep"}]})
        self.assertFalse(result["wake"])
        pending = inbox.list(ts=1000)
        self.assertEqual(pending[0]["previews"][0]["text"], "hello")
        self.assertNotIn("url", pending[0]["previews"][0]["attachments"][0])
        promoted = inbox.decide("stranger", "promote", ts=1001)
        self.assertTrue(promoted["ok"])
        tickets = GateTickets(TicketConfig(enabled=True, guild_id="g",
                                           parent_id="p"))
        opened = tickets.observe({"channel_id": "c1", "guild_id": "g",
                                  "parent_id": "p", "name": "ticket-7",
                                  "topic": "gate-ticket hello"})
        self.assertTrue(opened["wake"])
        self.assertTrue(tickets.whitelisted("c1"))
        tickets.close("c1")
        self.assertFalse(tickets.whitelisted("c1"))

    def test_backup_retention_sunday_weeklies(self):
        sys.path.insert(0, str(REPO / "tools" / "backup"))
        from retention import plan
        names = [f"resident-backup-2026-12-{day:02d}.zip"
                 for day in range(20, 29)]
        result = plan(names, keep_daily=7)
        self.assertIn("resident-backup-2026-12-20.zip", result["keep"])
        self.assertEqual(result["prune"], ["resident-backup-2026-12-21.zip"])

    def test_tune_and_schedule_examples(self):
        manifest = json.loads((REPO / "schedules/manifest.example.json").read_text())
        ids = {c["id"] for c in manifest["crons"]} | {h["id"] for h in manifest["hooks"]}
        self.assertTrue({"today-i-learned", "weekly-tune", "night-shelf",
                         "absence-watch", "active-conversation"} <= ids)
        examples = json.loads((REPO / "schedules/examples/muse-tasks.example.json").read_text())
        self.assertIn("EXAMPLE ONLY", examples["note"])
        # Tune pre-check runs against throwaway data; missing library is
        # reported, not hidden, and the script itself exits cleanly.
        out = self.run_tool("tools/tune/tune_check.py")
        self.assertIn("Tune mechanical pre-check", out)
