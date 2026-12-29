# agent-session

Design and schema notes for `tools/agent-session/agent_session.py` and
`tools/hooks/agent-session.sh`.

## Purpose

Track an external coding-agent session as plain, inspectable files without
hardcoding a vendor, credential, or persona:

1. Start a session and initial job (`start`).
2. Record job updates and terminal outcomes (`record`).
3. Detect sessions waiting for a decision without double-waking (`check-wake`
   and `tools/hooks/agent-session.sh`).
4. Let the resident or human explicitly continue (`continue`) or close
   (`close`).

## Lifecycle

Session statuses:
- `running` — exactly one job has status `running`.
- `waiting_decision` — no job is `running`; latest job is terminal.
- `closed` — explicitly concluded with `close_outcome` (`completed`,
  `abandoned`, or `superseded`).

Job statuses:
- `running` (`ended_at` must be `null`).
- Terminal: `done`, `failed`, `blocked`, `cancelled`, `orphaned` (`ended_at`
  must be a valid ISO-8601 timestamp).

Enforced transitions:
- `continue` is allowed only from `waiting_decision`.
- `record` cannot modify a closed session or revert a terminal job.
- `close` requires a non-`running` session unless `--force` is passed (which
  marks the running job `cancelled` and records `forced: true` in the event
  log).

## State schema (`sessions/<session_id>.json`)

`schema_version` is `1`. All fields below are required and validated before
every write and on every load:

```json
{
  "schema_version": 1,
  "session_id": "2026-12-26-a1b2c3",
  "label": "short-human-label",
  "status": "running",
  "created_at": "2026-12-26T20:45:00+00:00",
  "updated_at": "2026-12-26T20:45:00+00:00",
  "closed_at": null,
  "close_outcome": null,
  "external_id": null,
  "workdir": null,
  "active_job_id": "job-001",
  "jobs": [
    {
      "job_id": "job-001",
      "seq": 1,
      "summary": "initial task",
      "status": "running",
      "mode": "manual",
      "pid": null,
      "log_path": null,
      "started_at": "2026-12-26T20:45:00+00:00",
      "ended_at": null,
      "exit_code": null,
      "note": "",
      "artifacts": [],
      "wake_notified_at": null
    }
  ]
}
```

## Event log (`sessions/<session_id>.events.jsonl`)

Append-only JSONL, flushed with `fsync`. Each line has:
`{"ts","event","session_id","job_id","status","detail"}`.

Events currently emitted: `session_started`, `job_updated`, `job_finished`,
`session_continued`, `session_closed`, `wake_acked`.

## Wake & ack contract

`wakes/<session_id>.ack.json` stores:

```json
{
  "session_id": "2026-12-26-a1b2c3",
  "job_id": "job-001",
  "state": "done",
  "acked_at": "2026-12-26T20:50:00+00:00"
}
```

- `check-wake` emits a `job_attention` item for any `waiting_decision` session
  whose active/latest job is terminal and not yet matched by `(job_id, state)`
  in `wakes/<session_id>.ack.json`.
- Unreadable or invalid session JSON produces a `corrupt` wake item without
  overwriting the file.
- Exit codes: `0` (nothing pending / ack succeeded), `10` (wake items pending),
  `1` (error).
- `--dry-run` guarantees no ack or event writes.
- `tools/hooks/agent-session.sh` starts disabled unless
  `SPARK_IGNITION_AGENT_SESSION_HOOK=1`, supports `--dry-run`, and never mutates
  session state or acks wakes on its own.

## Failure modes handled

- **Path traversal / bad IDs:** `session_id` and `job_id` must match
  `^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$` and resolve inside the target storage
  directory. Empty strings are rejected.
- **Partial writes:** State and ack files are written via sibling temp file,
  `fsync`, and atomic `os.replace`.
- **Concurrent mutations:** Read-modify-write operations hold an advisory
  per-session `fcntl.flock` lock.
- **Corrupt JSON / tampered state:** Validation raises `CorruptStateError` on
  direct load and surfaces as an error in `status` or a `corrupt` wake in
  `check-wake` without silently resetting the file.
- **Duplicate wakes:** Ack deduplication is keyed on `(job_id, state)`; starting
  and finishing a new job via `continue` wakes again.
- **Invalid transitions:** Rejected with non-zero exit code before any write.

## Current scope

Implemented now: manual job registration (`mode: "manual"`), validated state
storage, atomic writes, per-session locking, lifecycle CLI, `check-wake` with
ack deduplication, and the disabled-by-default polling hook.

Not yet implemented in this slice: spawning subprocesses directly (`mode:
"spawned"`), automatic exit-code capture wrapper, PID liveness / orphan
probing, and stale-job timeouts.
