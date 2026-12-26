#!/usr/bin/env python3
"""External coding-agent session tracker (Commit 1: core state & CLI).

Tracks generalized coding-agent jobs as validated JSON state files with
append-only JSONL event logs under SPARK_IGNITION_DATA/agent-session/.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import secrets
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SCHEMA_VERSION = 1
ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")

SESSION_STATUSES = ("running", "waiting_decision", "closed")
JOB_STATUSES = ("running", "done", "failed", "blocked", "cancelled", "orphaned")
TERMINAL_JOB_STATUSES = ("done", "failed", "blocked", "cancelled", "orphaned")
CLOSE_OUTCOMES = ("completed", "abandoned", "superseded")
JOB_MODES = ("manual", "spawned")

EXIT_WAKE = 10

REQUIRED_SESSION_KEYS = (
    "schema_version",
    "session_id",
    "label",
    "status",
    "created_at",
    "updated_at",
    "closed_at",
    "close_outcome",
    "external_id",
    "workdir",
    "active_job_id",
    "jobs",
)

REQUIRED_JOB_KEYS = (
    "job_id",
    "seq",
    "summary",
    "status",
    "mode",
    "pid",
    "log_path",
    "started_at",
    "ended_at",
    "exit_code",
    "note",
    "artifacts",
    "wake_notified_at",
)


class SessionError(Exception):
    """Base error for validation, storage, or lifecycle failures."""


class ValidationError(SessionError):
    """Raised when an ID, timestamp, or state payload is invalid."""


class CorruptStateError(SessionError):
    """Raised when an existing session file cannot be parsed or validated."""


class TransitionError(SessionError):
    """Raised when a requested lifecycle transition is not allowed."""


class NotFoundError(SessionError):
    """Raised when a referenced session or job does not exist."""


def default_data_root() -> Path:
    env = os.environ.get("SPARK_IGNITION_DATA")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "data"


def get_tz() -> ZoneInfo:
    name = os.environ.get("SPARK_IGNITION_TZ", "UTC")
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise ValidationError(f"Unknown timezone in SPARK_IGNITION_TZ: {name}") from exc


def now_iso() -> str:
    return datetime.now(get_tz()).isoformat(timespec="seconds")


def validate_id(value: str, field: str = "id") -> str:
    if not isinstance(value, str) or not ID_RE.match(value):
        raise ValidationError(
            f"Invalid {field} {value!r}: must match {ID_RE.pattern}"
        )
    if value in (".", ".."):
        raise ValidationError(f"Invalid {field} {value!r}")
    return value


def validate_iso_timestamp(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{field} must be a non-empty ISO-8601 string")
    try:
        datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(f"{field} is not valid ISO-8601: {value!r}") from exc


def validate_session_state(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValidationError("Session state must be a JSON object")

    for key in REQUIRED_SESSION_KEYS:
        if key not in data:
            raise ValidationError(f"Missing required session field: {key}")

    if data["schema_version"] != SCHEMA_VERSION or isinstance(data["schema_version"], bool):
        raise ValidationError(
            f"Unsupported schema_version: {data['schema_version']!r} (expected {SCHEMA_VERSION})"
        )

    validate_id(data["session_id"], "session_id")

    if not isinstance(data["label"], str) or not data["label"].strip():
        raise ValidationError("label must be a non-empty string")

    status = data["status"]
    if status not in SESSION_STATUSES:
        raise ValidationError(f"Invalid session status: {status!r}")

    validate_iso_timestamp(data["created_at"], "created_at")
    validate_iso_timestamp(data["updated_at"], "updated_at")

    if status == "closed":
        validate_iso_timestamp(data["closed_at"], "closed_at")
        if data["close_outcome"] not in CLOSE_OUTCOMES:
            raise ValidationError(f"Invalid close_outcome: {data['close_outcome']!r}")
    else:
        if data["closed_at"] is not None:
            raise ValidationError("closed_at must be null when session is not closed")
        if data["close_outcome"] is not None:
            raise ValidationError("close_outcome must be null when session is not closed")

    for opt_str in ("external_id", "workdir", "active_job_id"):
        val = data[opt_str]
        if val is not None and not isinstance(val, str):
            raise ValidationError(f"{opt_str} must be a string or null")

    jobs = data["jobs"]
    if not isinstance(jobs, list) or not jobs:
        raise ValidationError("jobs must be a non-empty list")

    seen_job_ids: set[str] = set()
    running_count = 0
    for idx, job in enumerate(jobs):
        if not isinstance(job, dict):
            raise ValidationError(f"jobs[{idx}] must be an object")
        for key in REQUIRED_JOB_KEYS:
            if key not in job:
                raise ValidationError(f"Missing required job field jobs[{idx}].{key}")

        job_id = validate_id(job["job_id"], f"jobs[{idx}].job_id")
        if job_id in seen_job_ids:
            raise ValidationError(f"Duplicate job_id: {job_id!r}")
        seen_job_ids.add(job_id)

        if not isinstance(job["seq"], int) or isinstance(job["seq"], bool) or job["seq"] < 1:
            raise ValidationError(f"jobs[{idx}].seq must be a positive integer")
        if not isinstance(job["summary"], str):
            raise ValidationError(f"jobs[{idx}].summary must be a string")
        if job["status"] not in JOB_STATUSES:
            raise ValidationError(f"Invalid job status: {job['status']!r}")
        if job["mode"] not in JOB_MODES:
            raise ValidationError(f"Invalid job mode: {job['mode']!r}")
        if job["pid"] is not None and (not isinstance(job["pid"], int) or isinstance(job["pid"], bool)):
            raise ValidationError(f"jobs[{idx}].pid must be an integer or null")
        if job["log_path"] is not None and not isinstance(job["log_path"], str):
            raise ValidationError(f"jobs[{idx}].log_path must be a string or null")

        validate_iso_timestamp(job["started_at"], f"jobs[{idx}].started_at")

        if job["status"] == "running":
            running_count += 1
            if job["ended_at"] is not None:
                raise ValidationError(f"jobs[{idx}].ended_at must be null while running")
        else:
            validate_iso_timestamp(job["ended_at"], f"jobs[{idx}].ended_at")

        if job["exit_code"] is not None and (
            not isinstance(job["exit_code"], int) or isinstance(job["exit_code"], bool)
        ):
            raise ValidationError(f"jobs[{idx}].exit_code must be an integer or null")
        if not isinstance(job["note"], str):
            raise ValidationError(f"jobs[{idx}].note must be a string")
        if not isinstance(job["artifacts"], list) or not all(
            isinstance(a, str) for a in job["artifacts"]
        ):
            raise ValidationError(f"jobs[{idx}].artifacts must be a list of strings")
        if job["wake_notified_at"] is not None:
            validate_iso_timestamp(job["wake_notified_at"], f"jobs[{idx}].wake_notified_at")

    if running_count > 1:
        raise ValidationError("Session cannot have more than one running job")
    if status == "running" and running_count != 1:
        raise ValidationError("Running session must have exactly one running job")
    if status in ("waiting_decision", "closed") and running_count != 0:
        raise ValidationError(f"Session with status {status!r} cannot have running jobs")

    if data["active_job_id"] is not None and data["active_job_id"] not in seen_job_ids:
        raise ValidationError(
            f"active_job_id {data['active_job_id']!r} not found in jobs"
        )

    return data


def _base_dir(data_root: Path | None = None) -> Path:
    return (data_root if data_root is not None else default_data_root()) / "agent-session"


def _sessions_dir(data_root: Path | None = None) -> Path:
    return _base_dir(data_root) / "sessions"


def _locks_dir(data_root: Path | None = None) -> Path:
    return _base_dir(data_root) / "locks"


def _wakes_dir(data_root: Path | None = None) -> Path:
    return _base_dir(data_root) / "wakes"


def _resolve_contained(directory: Path, filename: str) -> Path:
    dir_resolved = directory.resolve()
    target = (dir_resolved / filename).resolve()
    if target.parent != dir_resolved:
        raise ValidationError(f"Path escapes storage directory: {filename!r}")
    return target


def session_path(session_id: str, data_root: Path | None = None) -> Path:
    validate_id(session_id, "session_id")
    return _resolve_contained(_sessions_dir(data_root), f"{session_id}.json")


def events_path(session_id: str, data_root: Path | None = None) -> Path:
    validate_id(session_id, "session_id")
    return _resolve_contained(_sessions_dir(data_root), f"{session_id}.events.jsonl")


def _lock_path(session_id: str, data_root: Path | None = None) -> Path:
    validate_id(session_id, "session_id")
    return _resolve_contained(_locks_dir(data_root), f"{session_id}.lock")


def wake_ack_path(session_id: str, data_root: Path | None = None) -> Path:
    validate_id(session_id, "session_id")
    return _resolve_contained(_wakes_dir(data_root), f"{session_id}.ack.json")


def _atomic_write_raw_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, indent=2, sort_keys=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


@contextmanager
def session_lock(session_id: str, data_root: Path | None = None) -> Iterator[None]:
    lpath = _lock_path(session_id, data_root)
    lpath.parent.mkdir(parents=True, exist_ok=True)
    with lpath.open("a+", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    validate_session_state(payload)
    _atomic_write_raw_json(path, payload)


def append_event(
    session_id: str,
    event: str,
    status: str,
    job_id: str | None = None,
    detail: dict[str, Any] | None = None,
    data_root: Path | None = None,
) -> None:
    epath = events_path(session_id, data_root)
    epath.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": now_iso(),
        "event": event,
        "session_id": session_id,
        "job_id": job_id,
        "status": status,
        "detail": detail or {},
    }
    with epath.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, separators=(",", ":")) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def load_session(session_id: str, data_root: Path | None = None) -> dict[str, Any]:
    path = session_path(session_id, data_root)
    if not path.exists():
        raise NotFoundError(f"Session not found: {session_id}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CorruptStateError(f"Corrupt JSON in session {session_id}: {exc}") from exc
    except OSError as exc:
        raise CorruptStateError(f"Unable to read session {session_id}: {exc}") from exc
    try:
        return validate_session_state(raw)
    except ValidationError as exc:
        raise CorruptStateError(f"Invalid state in session {session_id}: {exc}") from exc


def _generate_session_id() -> str:
    stamp = datetime.now(get_tz()).strftime("%Y-%m-%d")
    return f"{stamp}-{secrets.token_hex(3)}"


def _new_job(seq: int, summary: str, started_at: str) -> dict[str, Any]:
    return {
        "job_id": f"job-{seq:03d}",
        "seq": seq,
        "summary": summary,
        "status": "running",
        "mode": "manual",
        "pid": None,
        "log_path": None,
        "started_at": started_at,
        "ended_at": None,
        "exit_code": None,
        "note": "",
        "artifacts": [],
        "wake_notified_at": None,
    }


def start_session(
    label: str,
    summary: str = "",
    session_id: str | None = None,
    workdir: str | None = None,
    external_id: str | None = None,
    data_root: Path | None = None,
) -> dict[str, Any]:
    if not label or not label.strip():
        raise ValidationError("label must be non-empty")
    sid = validate_id(session_id, "session_id") if session_id is not None else _generate_session_id()
    with session_lock(sid, data_root):
        path = session_path(sid, data_root)
        if path.exists():
            raise TransitionError(f"Session already exists: {sid}")
        ts = now_iso()
        job = _new_job(1, summary, ts)
        state: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "session_id": sid,
            "label": label.strip(),
            "status": "running",
            "created_at": ts,
            "updated_at": ts,
            "closed_at": None,
            "close_outcome": None,
            "external_id": external_id,
            "workdir": workdir,
            "active_job_id": job["job_id"],
            "jobs": [job],
        }
        atomic_write_json(path, state)
        append_event(
            sid,
            "session_started",
            "running",
            job_id=job["job_id"],
            detail={"label": state["label"], "summary": summary},
            data_root=data_root,
        )
        return state


def _find_job(state: dict[str, Any], job_id: str | None) -> dict[str, Any]:
    target = job_id or state["active_job_id"]
    if not target:
        raise NotFoundError(f"No active job in session {state['session_id']}")
    validate_id(target, "job_id")
    for job in state["jobs"]:
        if job["job_id"] == target:
            return job
    raise NotFoundError(f"Job {target!r} not found in session {state['session_id']}")


def record_job(
    session_id: str,
    state_value: str,
    job_id: str | None = None,
    exit_code: int | None = None,
    note: str | None = None,
    artifacts: list[str] | None = None,
    data_root: Path | None = None,
) -> dict[str, Any]:
    validate_id(session_id, "session_id")
    if state_value not in JOB_STATUSES:
        raise ValidationError(f"Invalid job state: {state_value!r}")

    with session_lock(session_id, data_root):
        state = load_session(session_id, data_root)
        if state["status"] == "closed":
            raise TransitionError(f"Cannot record job status on closed session {session_id}")
        job = _find_job(state, job_id)
        if job["status"] in TERMINAL_JOB_STATUSES:
            raise TransitionError(
                f"Job {job['job_id']} is already terminal ({job['status']}); use continue to start a new job"
            )

        ts = now_iso()
        job["status"] = state_value
        if note is not None:
            job["note"] = note
        if exit_code is not None:
            job["exit_code"] = exit_code
        if artifacts:
            for art in artifacts:
                if art not in job["artifacts"]:
                    job["artifacts"].append(art)

        if state_value in TERMINAL_JOB_STATUSES:
            job["ended_at"] = ts
            state["status"] = "waiting_decision"
            event_name = "job_finished"
        else:
            event_name = "job_updated"

        state["updated_at"] = ts
        atomic_write_json(session_path(session_id, data_root), state)
        append_event(
            session_id,
            event_name,
            state_value,
            job_id=job["job_id"],
            detail={
                "exit_code": job["exit_code"],
                "note": job["note"],
                "artifacts": list(job["artifacts"]),
            },
            data_root=data_root,
        )
        return state


def continue_session(
    session_id: str,
    summary: str = "",
    external_id: str | None = None,
    data_root: Path | None = None,
) -> dict[str, Any]:
    validate_id(session_id, "session_id")
    with session_lock(session_id, data_root):
        state = load_session(session_id, data_root)
        if state["status"] == "closed":
            raise TransitionError(f"Cannot continue closed session {session_id}")
        if state["status"] == "running":
            raise TransitionError(
                f"Cannot continue session {session_id} while job {state['active_job_id']} is still running"
            )

        ts = now_iso()
        next_seq = max(j["seq"] for j in state["jobs"]) + 1
        job = _new_job(next_seq, summary, ts)
        state["jobs"].append(job)
        state["active_job_id"] = job["job_id"]
        state["status"] = "running"
        state["updated_at"] = ts
        if external_id is not None:
            state["external_id"] = external_id

        atomic_write_json(session_path(session_id, data_root), state)
        append_event(
            session_id,
            "session_continued",
            "running",
            job_id=job["job_id"],
            detail={"summary": summary},
            data_root=data_root,
        )
        return state


def close_session(
    session_id: str,
    outcome: str = "completed",
    note: str = "",
    force: bool = False,
    data_root: Path | None = None,
) -> dict[str, Any]:
    validate_id(session_id, "session_id")
    if outcome not in CLOSE_OUTCOMES:
        raise ValidationError(f"Invalid close outcome: {outcome!r}")

    with session_lock(session_id, data_root):
        state = load_session(session_id, data_root)
        if state["status"] == "closed":
            raise TransitionError(f"Session {session_id} is already closed")

        forced = False
        ts = now_iso()
        if state["status"] == "running":
            if not force:
                raise TransitionError(
                    f"Cannot close running session {session_id} without --force"
                )
            forced = True
            for job in state["jobs"]:
                if job["status"] == "running":
                    job["status"] = "cancelled"
                    job["ended_at"] = ts
                    if note:
                        job["note"] = note

        state["status"] = "closed"
        state["closed_at"] = ts
        state["close_outcome"] = outcome
        state["updated_at"] = ts

        atomic_write_json(session_path(session_id, data_root), state)
        append_event(
            session_id,
            "session_closed",
            "closed",
            job_id=state["active_job_id"],
            detail={"outcome": outcome, "note": note, "forced": forced},
            data_root=data_root,
        )
        return state


def list_sessions(
    include_closed: bool = False,
    state_filter: str | None = None,
    data_root: Path | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    if state_filter is not None and state_filter not in SESSION_STATUSES:
        raise ValidationError(f"Invalid state filter: {state_filter!r}")
    sdir = _sessions_dir(data_root)
    if not sdir.exists():
        return [], []

    sessions: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for path in sorted(sdir.glob("*.json")):
        sid = path.stem
        try:
            state = load_session(sid, data_root)
        except SessionError as exc:
            errors.append({"session_id": sid, "error": str(exc)})
            continue
        if state_filter is not None:
            if state["status"] != state_filter:
                continue
        elif not include_closed and state["status"] == "closed":
            continue
        sessions.append(state)
    return sessions, errors


def load_wake_ack(session_id: str, data_root: Path | None = None) -> dict[str, Any] | None:
    path = wake_ack_path(session_id, data_root)
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(raw, dict):
        return None
    if not isinstance(raw.get("job_id"), str) or not isinstance(raw.get("state"), str):
        return None
    return raw


def ack_wake(
    session_id: str,
    job_id: str,
    dry_run: bool = False,
    data_root: Path | None = None,
) -> dict[str, Any]:
    validate_id(session_id, "session_id")
    validate_id(job_id, "job_id")
    with session_lock(session_id, data_root):
        state = load_session(session_id, data_root)
        if state["status"] == "closed":
            raise TransitionError(f"Cannot ack wake on closed session {session_id}")
        job = _find_job(state, job_id)
        if job["status"] not in TERMINAL_JOB_STATUSES:
            raise TransitionError(
                f"Job {job_id} in session {session_id} is not terminal ({job['status']})"
            )
        payload = {
            "session_id": session_id,
            "job_id": job_id,
            "state": job["status"],
            "acked_at": now_iso(),
        }
        if not dry_run:
            _atomic_write_raw_json(wake_ack_path(session_id, data_root), payload)
            append_event(
                session_id,
                "wake_acked",
                job["status"],
                job_id=job_id,
                detail={"acked_at": payload["acked_at"]},
                data_root=data_root,
            )
        return payload


def check_wakes(
    session_id: str | None = None,
    data_root: Path | None = None,
) -> list[dict[str, Any]]:
    wakes: list[dict[str, Any]] = []
    if session_id is not None:
        validate_id(session_id, "session_id")
        try:
            state = load_session(session_id, data_root)
        except CorruptStateError as exc:
            return [{"kind": "corrupt", "session_id": session_id, "error": str(exc)}]
        candidates = [state]
    else:
        sdir = _sessions_dir(data_root)
        if not sdir.exists():
            return []
        candidates = []
        for path in sorted(sdir.glob("*.json")):
            sid = path.stem
            try:
                candidates.append(load_session(sid, data_root))
            except SessionError as exc:
                wakes.append({"kind": "corrupt", "session_id": sid, "error": str(exc)})

    for state in candidates:
        if state["status"] != "waiting_decision":
            continue
        active = next(
            (j for j in state["jobs"] if j["job_id"] == state["active_job_id"]),
            state["jobs"][-1],
        )
        if active["status"] not in TERMINAL_JOB_STATUSES:
            continue
        ack = load_wake_ack(state["session_id"], data_root)
        if ack and ack.get("job_id") == active["job_id"] and ack.get("state") == active["status"]:
            continue
        wakes.append({
            "kind": "job_attention",
            "session_id": state["session_id"],
            "label": state["label"],
            "job_id": active["job_id"],
            "state": active["status"],
            "exit_code": active["exit_code"],
            "note": active["note"],
            "log_path": active["log_path"],
            "ended_at": active["ended_at"],
        })
    return wakes


def _parse_ack_target(value: str) -> tuple[str, str]:
    if ":" not in value:
        raise ValidationError(
            f"Invalid --ack value {value!r}: expected <session_id>:<job_id>"
        )
    sid, jid = value.split(":", 1)
    return validate_id(sid, "session_id"), validate_id(jid, "job_id")


def _format_wake_line(item: dict[str, Any]) -> str:
    if item["kind"] == "corrupt":
        return f"WAKE corrupt {item['session_id']}: {item['error']}"
    exit_part = f" exit={item['exit_code']}" if item["exit_code"] is not None else ""
    note_part = f" note={item['note']!r}" if item["note"] else ""
    return (
        f"WAKE {item['session_id']} label={item['label']} "
        f"job={item['job_id']}({item['state']}){exit_part}{note_part}"
    )


def _format_session_line(state: dict[str, Any]) -> str:
    active = next(
        (j for j in state["jobs"] if j["job_id"] == state["active_job_id"]),
        state["jobs"][-1],
    )
    return (
        f"{state['session_id']} [{state['status']}] "
        f"label={state['label']} job={active['job_id']}({active['status']})"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent_session.py",
        description="Track external coding-agent sessions in validated JSON files.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_start = sub.add_parser("start", help="Start a new session and initial job.")
    p_start.add_argument("--label", required=True, help="Short human label for the session.")
    p_start.add_argument("--session-id", dest="session_id", default=None)
    p_start.add_argument("--summary", default="", help="Summary of the initial job.")
    p_start.add_argument("--workdir", default=None, help="Runtime working directory note.")
    p_start.add_argument("--external-id", dest="external_id", default=None)
    p_start.add_argument("--json", action="store_true", help="Emit JSON output.")

    p_record = sub.add_parser("record", help="Record job status update or completion.")
    p_record.add_argument("--session", required=True)
    p_record.add_argument("--job", default=None)
    p_record.add_argument("--state", required=True, choices=JOB_STATUSES)
    p_record.add_argument("--exit-code", dest="exit_code", type=int, default=None)
    p_record.add_argument("--note", default=None)
    p_record.add_argument("--artifact", action="append", default=[])
    p_record.add_argument("--json", action="store_true")

    p_status = sub.add_parser("status", help="Inspect one session or list sessions.")
    p_status.add_argument("--session", default=None)
    p_status.add_argument("--all", action="store_true", help="Include closed sessions.")
    p_status.add_argument("--state", default=None, choices=SESSION_STATUSES)
    p_status.add_argument("--json", action="store_true")

    p_cont = sub.add_parser("continue", help="Start a follow-up job in an open session.")
    p_cont.add_argument("--session", required=True)
    p_cont.add_argument("--summary", default="")
    p_cont.add_argument("--external-id", dest="external_id", default=None)
    p_cont.add_argument("--json", action="store_true")

    p_close = sub.add_parser("close", help="Explicitly close a session.")
    p_close.add_argument("--session", required=True)
    p_close.add_argument("--outcome", default="completed", choices=CLOSE_OUTCOMES)
    p_close.add_argument("--note", default="")
    p_close.add_argument("--force", action="store_true")
    p_close.add_argument("--json", action="store_true")

    p_wake = sub.add_parser("check-wake", help="Check open sessions needing a wake or ack one.")
    p_wake.add_argument("--session", default=None)
    p_wake.add_argument("--dry-run", action="store_true", help="Do not write ack or event files.")
    p_wake.add_argument(
        "--ack",
        default=None,
        metavar="SESSION:JOB",
        help="Acknowledge wake for a terminal job (SESSION:JOB).",
    )
    p_wake.add_argument("--json", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "start":
            state = start_session(
                label=args.label,
                summary=args.summary,
                session_id=args.session_id,
                workdir=args.workdir,
                external_id=args.external_id,
            )
            if args.json:
                print(json.dumps(state, indent=2))
            else:
                print(f"started {_format_session_line(state)}")
            return 0

        if args.command == "record":
            state = record_job(
                session_id=args.session,
                state_value=args.state,
                job_id=args.job,
                exit_code=args.exit_code,
                note=args.note,
                artifacts=args.artifact,
            )
            if args.json:
                print(json.dumps(state, indent=2))
            else:
                print(f"recorded {_format_session_line(state)}")
            return 0

        if args.command == "status":
            if args.session:
                state = load_session(args.session)
                if args.json:
                    print(json.dumps(state, indent=2))
                else:
                    print(_format_session_line(state))
                return 0
            sessions, errors = list_sessions(
                include_closed=args.all,
                state_filter=args.state,
            )
            if args.json:
                print(json.dumps({"sessions": sessions, "errors": errors}, indent=2))
            else:
                for state in sessions:
                    print(_format_session_line(state))
                for err in errors:
                    print(f"CORRUPT {err['session_id']}: {err['error']}", file=sys.stderr)
                if not sessions and not errors:
                    print("no matching sessions")
            return 1 if errors else 0

        if args.command == "continue":
            state = continue_session(
                session_id=args.session,
                summary=args.summary,
                external_id=args.external_id,
            )
            if args.json:
                print(json.dumps(state, indent=2))
            else:
                print(f"continued {_format_session_line(state)}")
            return 0

        if args.command == "close":
            state = close_session(
                session_id=args.session,
                outcome=args.outcome,
                note=args.note,
                force=args.force,
            )
            if args.json:
                print(json.dumps(state, indent=2))
            else:
                print(f"closed {_format_session_line(state)} outcome={state['close_outcome']}")
            return 0

        if args.command == "check-wake":
            if args.ack is not None:
                sid, jid = _parse_ack_target(args.ack)
                payload = ack_wake(sid, jid, dry_run=args.dry_run)
                if args.json:
                    print(json.dumps({"acked": payload, "dry_run": args.dry_run}, indent=2))
                else:
                    prefix = "dry-run ack" if args.dry_run else "acked"
                    print(f"{prefix} {sid}:{jid} ({payload['state']})")
                return 0
            wakes = check_wakes(session_id=args.session)
            if args.json:
                print(json.dumps({"wakes": wakes, "dry_run": args.dry_run}, indent=2))
            else:
                for item in wakes:
                    print(_format_wake_line(item))
                if not wakes:
                    print("no wakes pending")
            return EXIT_WAKE if wakes else 0

        parser.error(f"Unknown command: {args.command}")
        return 2
    except SessionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
