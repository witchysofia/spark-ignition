"""Tests for tools/agent-session/agent_session.py (Commit 1)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL_DIR = REPO_ROOT / "tools" / "agent-session"
SCRIPT = TOOL_DIR / "agent_session.py"

if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import agent_session  # noqa: E402


class AgentSessionTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run_cli(self, *args: str, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["SPARK_IGNITION_DATA"] = str(self.data_root)
        env["SPARK_IGNITION_TZ"] = "UTC"
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            env=env,
        )

    def _read_events(self, session_id: str) -> list[dict]:
        epath = agent_session.events_path(session_id, self.data_root)
        lines = epath.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]

    def test_full_lifecycle_via_cli(self) -> None:
        r = self._run_cli(
            "start", "--session-id", "sess-1", "--label", "refactor",
            "--summary", "first pass", "--json",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(r.stdout)
        self.assertEqual(s["status"], "running")
        self.assertEqual(s["active_job_id"], "job-001")

        r = self._run_cli(
            "record", "--session", "sess-1", "--state", "done",
            "--exit-code", "0", "--note", "tests green",
            "--artifact", "abc123", "--json",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(r.stdout)
        self.assertEqual(s["status"], "waiting_decision")
        self.assertEqual(s["jobs"][0]["exit_code"], 0)
        self.assertEqual(s["jobs"][0]["artifacts"], ["abc123"])
        self.assertIsNotNone(s["jobs"][0]["ended_at"])

        r = self._run_cli(
            "continue", "--session", "sess-1", "--summary", "follow-up", "--json",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(r.stdout)
        self.assertEqual(s["status"], "running")
        self.assertEqual(s["active_job_id"], "job-002")
        self.assertEqual(len(s["jobs"]), 2)

        r = self._run_cli(
            "record", "--session", "sess-1", "--state", "failed",
            "--exit-code", "2", "--note", "lint error", "--json",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(r.stdout)
        self.assertEqual(s["status"], "waiting_decision")
        self.assertEqual(s["jobs"][1]["status"], "failed")

        r = self._run_cli(
            "close", "--session", "sess-1", "--outcome", "completed",
            "--note", "wrapped up", "--json",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(r.stdout)
        self.assertEqual(s["status"], "closed")
        self.assertEqual(s["close_outcome"], "completed")
        self.assertIsNotNone(s["closed_at"])

        # Default status hides closed; --all shows it.
        r_open = self._run_cli("status", "--json")
        self.assertEqual(r_open.returncode, 0)
        self.assertEqual(json.loads(r_open.stdout)["sessions"], [])

        r_all = self._run_cli("status", "--all", "--json")
        self.assertEqual(r_all.returncode, 0)
        self.assertEqual(len(json.loads(r_all.stdout)["sessions"]), 1)

        events = [e["event"] for e in self._read_events("sess-1")]
        self.assertEqual(
            events,
            [
                "session_started",
                "job_finished",
                "session_continued",
                "job_finished",
                "session_closed",
            ],
        )

    def test_invalid_transitions_do_not_mutate_state(self) -> None:
        agent_session.start_session("demo", session_id="s-inv", data_root=self.data_root)
        spath = agent_session.session_path("s-inv", self.data_root)
        before = spath.read_text(encoding="utf-8")

        # Cannot continue while running.
        with self.assertRaises(agent_session.TransitionError):
            agent_session.continue_session("s-inv", data_root=self.data_root)
        self.assertEqual(spath.read_text(encoding="utf-8"), before)

        # Cannot close while running without force.
        with self.assertRaises(agent_session.TransitionError):
            agent_session.close_session("s-inv", data_root=self.data_root)
        self.assertEqual(spath.read_text(encoding="utf-8"), before)

        # Finish job then try re-recording it.
        agent_session.record_job("s-inv", "done", data_root=self.data_root)
        after_done = spath.read_text(encoding="utf-8")
        with self.assertRaises(agent_session.TransitionError):
            agent_session.record_job("s-inv", "running", data_root=self.data_root)
        self.assertEqual(spath.read_text(encoding="utf-8"), after_done)

        # Close and reject continue/record/close.
        agent_session.close_session("s-inv", data_root=self.data_root)
        after_close = spath.read_text(encoding="utf-8")
        with self.assertRaises(agent_session.TransitionError):
            agent_session.continue_session("s-inv", data_root=self.data_root)
        with self.assertRaises(agent_session.TransitionError):
            agent_session.record_job("s-inv", "done", data_root=self.data_root)
        with self.assertRaises(agent_session.TransitionError):
            agent_session.close_session("s-inv", data_root=self.data_root)
        self.assertEqual(spath.read_text(encoding="utf-8"), after_close)

    def test_force_close_cancels_running_job(self) -> None:
        agent_session.start_session("demo", session_id="s-force", data_root=self.data_root)
        state = agent_session.close_session(
            "s-force", outcome="abandoned", note="stopped", force=True,
            data_root=self.data_root,
        )
        self.assertEqual(state["status"], "closed")
        self.assertEqual(state["jobs"][0]["status"], "cancelled")
        self.assertIsNotNone(state["jobs"][0]["ended_at"])
        self.assertTrue(self._read_events("s-force")[-1]["detail"]["forced"])

    def test_path_traversal_rejected(self) -> None:
        for bad in ("../escape", "a/b", "a\\b", "..", ".", "bad id", ""):
            with self.assertRaises(agent_session.ValidationError, msg=bad):
                agent_session.start_session("x", session_id=bad, data_root=self.data_root)
        r = self._run_cli("start", "--session-id", "../escape", "--label", "x")
        self.assertNotEqual(r.returncode, 0)

    def test_corrupt_json_detected(self) -> None:
        sdir = self.data_root / "agent-session" / "sessions"
        sdir.mkdir(parents=True, exist_ok=True)
        bad_file = sdir / "corrupt-1.json"
        bad_file.write_text("{not valid json", encoding="utf-8")

        with self.assertRaises(agent_session.CorruptStateError):
            agent_session.load_session("corrupt-1", data_root=self.data_root)

        r = self._run_cli("status", "--session", "corrupt-1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Corrupt JSON", r.stderr)

        r_list = self._run_cli("status", "--json")
        self.assertEqual(r_list.returncode, 1)
        payload = json.loads(r_list.stdout)
        self.assertEqual(len(payload["errors"]), 1)
        self.assertEqual(payload["errors"][0]["session_id"], "corrupt-1")

    def test_tz_and_data_root_env_overrides(self) -> None:
        r = self._run_cli(
            "start", "--session-id", "tz-test", "--label", "tz", "--json",
            env_extra={"SPARK_IGNITION_TZ": "America/Sao_Paulo"},
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(r.stdout)
        self.assertTrue(
            s["created_at"].endswith("-03:00") or s["created_at"].endswith("-02:00"),
            s["created_at"],
        )
        self.assertTrue(
            (self.data_root / "agent-session" / "sessions" / "tz-test.json").exists()
        )

    def test_empty_status_returns_zero(self) -> None:
        r = self._run_cli("status")
        self.assertEqual(r.returncode, 0)
        self.assertIn("no matching sessions", r.stdout)

    def test_duplicate_session_id_rejected(self) -> None:
        agent_session.start_session("one", session_id="dup-1", data_root=self.data_root)
        with self.assertRaises(agent_session.TransitionError):
            agent_session.start_session("two", session_id="dup-1", data_root=self.data_root)

    def test_check_wake_and_ack_dedupe(self) -> None:
        # Empty directory -> no wakes (exit 0).
        r = self._run_cli("check-wake", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["wakes"], [])

        # Running session -> no wakes.
        agent_session.start_session("build", session_id="w-1", data_root=self.data_root)
        r = self._run_cli("check-wake", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["wakes"], [])

        # Finish job -> wake emitted (exit 10).
        agent_session.record_job(
            "w-1", "done", exit_code=0, note="ready", data_root=self.data_root
        )
        r = self._run_cli("check-wake", "--json")
        self.assertEqual(r.returncode, 10, r.stderr)
        wakes = json.loads(r.stdout)["wakes"]
        self.assertEqual(len(wakes), 1)
        self.assertEqual(wakes[0]["kind"], "job_attention")
        self.assertEqual(wakes[0]["session_id"], "w-1")
        self.assertEqual(wakes[0]["job_id"], "job-001")
        self.assertEqual(wakes[0]["state"], "done")

        # Dry-run ack writes nothing; wake remains pending.
        r_dry = self._run_cli("check-wake", "--ack", "w-1:job-001", "--dry-run", "--json")
        self.assertEqual(r_dry.returncode, 0, r_dry.stderr)
        self.assertTrue(json.loads(r_dry.stdout)["dry_run"])
        self.assertFalse(agent_session.wake_ack_path("w-1", self.data_root).exists())
        self.assertEqual(self._run_cli("check-wake").returncode, 10)

        # Real ack deduplicates subsequent check-wake calls.
        r_ack = self._run_cli("check-wake", "--ack", "w-1:job-001", "--json")
        self.assertEqual(r_ack.returncode, 0, r_ack.stderr)
        self.assertTrue(agent_session.wake_ack_path("w-1", self.data_root).exists())
        self.assertEqual(self._run_cli("check-wake").returncode, 0)

        # Continue and finish a second job -> wakes again for job-002.
        agent_session.continue_session("w-1", summary="round 2", data_root=self.data_root)
        self.assertEqual(self._run_cli("check-wake").returncode, 0)
        agent_session.record_job("w-1", "blocked", note="need input", data_root=self.data_root)
        r2 = self._run_cli("check-wake", "--json")
        self.assertEqual(r2.returncode, 10, r2.stderr)
        wakes2 = json.loads(r2.stdout)["wakes"]
        self.assertEqual(len(wakes2), 1)
        self.assertEqual(wakes2[0]["job_id"], "job-002")
        self.assertEqual(wakes2[0]["state"], "blocked")

        # Closed session produces no wakes.
        agent_session.close_session("w-1", outcome="completed", data_root=self.data_root)
        self.assertEqual(self._run_cli("check-wake").returncode, 0)

    def test_check_wake_reports_corrupt_state(self) -> None:
        sdir = self.data_root / "agent-session" / "sessions"
        sdir.mkdir(parents=True, exist_ok=True)
        bad = sdir / "bad-wake.json"
        bad.write_text("{broken", encoding="utf-8")

        r = self._run_cli("check-wake", "--json")
        self.assertEqual(r.returncode, 10)
        wakes = json.loads(r.stdout)["wakes"]
        self.assertEqual(len(wakes), 1)
        self.assertEqual(wakes[0]["kind"], "corrupt")
        self.assertEqual(wakes[0]["session_id"], "bad-wake")
        self.assertEqual(bad.read_text(encoding="utf-8"), "{broken")

    def test_check_wake_ack_rejects_running_or_malformed(self) -> None:
        agent_session.start_session("run", session_id="w-run", data_root=self.data_root)
        self.assertEqual(self._run_cli("check-wake", "--ack", "w-run:job-001").returncode, 1)
        self.assertEqual(self._run_cli("check-wake", "--ack", "no-colon").returncode, 1)

    def test_hook_disabled_by_default_and_dry_run(self) -> None:
        hook = REPO_ROOT / "tools" / "hooks" / "agent-session.sh"
        agent_session.start_session("job", session_id="h-1", data_root=self.data_root)
        agent_session.record_job("h-1", "done", exit_code=0, data_root=self.data_root)

        env = os.environ.copy()
        env["SPARK_IGNITION_DATA"] = str(self.data_root)
        env["SPARK_IGNITION_TZ"] = "UTC"
        env.pop("SPARK_IGNITION_AGENT_SESSION_HOOK", None)
        env.pop("HATCH_HOOK_RUNTIME", None)

        # Disabled by default -> silent, exit 0.
        r_off = subprocess.run(["bash", str(hook)], capture_output=True, text=True, env=env)
        self.assertEqual(r_off.returncode, 0, r_off.stderr)
        self.assertIn("disabled", r_off.stdout)

        # Enabled + --dry-run -> reports wake without writing ack file.
        env["SPARK_IGNITION_AGENT_SESSION_HOOK"] = "1"
        r_on = subprocess.run(
            ["bash", str(hook), "--dry-run"], capture_output=True, text=True, env=env
        )
        self.assertEqual(r_on.returncode, 0, r_on.stderr)
        self.assertIn("WAKE:", r_on.stdout)
        self.assertIn("h-1", r_on.stdout)
        self.assertFalse(agent_session.wake_ack_path("h-1", self.data_root).exists())

        # With HATCH_HOOK_RUNTIME stub -> calls wake() and silent().
        rt = self.data_root / "runtime.sh"
        events_log = self.data_root / "hook_events.txt"
        rt.write_text(
            f'log() {{ printf "LOG:%s\\n" "$1" >> "{events_log}"; }}\n'
            f'wake() {{ printf "WAKE:%s\\n" "$1" >> "{events_log}"; }}\n'
            f'silent() {{ printf "SILENT:%s\\n" "$1" >> "{events_log}"; }}\n',
            encoding="utf-8",
        )
        env["HATCH_HOOK_RUNTIME"] = str(rt)
        r_rt = subprocess.run(
            ["bash", str(hook), "--dry-run"], capture_output=True, text=True, env=env
        )
        self.assertEqual(r_rt.returncode, 0, r_rt.stderr)
        recorded = events_log.read_text(encoding="utf-8")
        self.assertIn("WAKE:agent-session needs attention", recorded)

        # After ack -> calls silent().
        agent_session.ack_wake("h-1", "job-001", data_root=self.data_root)
        events_log.write_text("", encoding="utf-8")
        r_rt2 = subprocess.run(
            ["bash", str(hook), "--dry-run"], capture_output=True, text=True, env=env
        )
        self.assertEqual(r_rt2.returncode, 0, r_rt2.stderr)
        self.assertIn("SILENT:no agent-session wakes pending", events_log.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
