# agent-session

Small, file-based tracker for external coding-agent sessions. Uses Python stdlib
only, validates state before writing, and leaves continue/close decisions to the
resident or human.

## Environment variables

- `SPARK_IGNITION_DATA` — data root (defaults to `<repo>/data`). Runtime state
  lands under `<data-root>/agent-session/`.
- `SPARK_IGNITION_TZ` — timezone for ISO-8601 timestamps (defaults to `UTC`).
- `SPARK_IGNITION_AGENT_SESSION_HOOK` — set to `1` to enable
  `tools/hooks/agent-session.sh` (disabled by default).
- `SPARK_IGNITION_AGENT_SESSION_TOOL` — optional path override for
  `agent_session.py` used by the hook.

## Runtime layout (gitignored)

```text
data/agent-session/
  sessions/<session_id>.json          # Validated session state (atomic replace)
  sessions/<session_id>.events.jsonl  # Append-only lifecycle event log
  locks/<session_id>.lock             # Advisory fcntl lock for mutations
  wakes/<session_id>.ack.json         # Per-(job_id, state) wake ack record
```

## CLI commands

Entry point: `python3 tools/agent-session/agent_session.py <command> [flags]`

```bash
# Start a session and initial job (job-001)
python3 tools/agent-session/agent_session.py start \
  --label "refactor-parser" --summary "initial pass"

# Record progress or completion
python3 tools/agent-session/agent_session.py record \
  --session <session_id> --state done --exit-code 0 \
  --note "tests green" --artifact <ref>

# Inspect one session or list open sessions (--all includes closed)
python3 tools/agent-session/agent_session.py status --session <session_id>
python3 tools/agent-session/agent_session.py status --all --json

# Start a follow-up job in a waiting_decision session
python3 tools/agent-session/agent_session.py continue \
  --session <session_id> --summary "address review feedback"

# Explicitly close a session (--force cancels a running job)
python3 tools/agent-session/agent_session.py close \
  --session <session_id> --outcome completed --note "merged"

# Check for pending wakes (exit 0 = quiet, 10 = wake pending, 1 = error)
python3 tools/agent-session/agent_session.py check-wake --json

# Acknowledge a delivered wake (add --dry-run to preview without writing)
python3 tools/agent-session/agent_session.py check-wake \
  --ack <session_id>:<job_id>
```

## Hook (`tools/hooks/agent-session.sh`)

The polling hook starts disabled by default and never closes, continues, or
acknowledges a session on its own:

```bash
# Disabled by default (silent, exit 0)
bash tools/hooks/agent-session.sh

# Dry-run enabled check
SPARK_IGNITION_AGENT_SESSION_HOOK=1 bash tools/hooks/agent-session.sh --dry-run
```

If `HATCH_HOOK_RUNTIME` is set and readable, the hook calls `log`, `wake`, and
`silent`. Otherwise it prints plain `SILENT:` / `WAKE:` lines to stdout.

See [docs/agent-session.md](../../docs/agent-session.md) for schemas, exit
codes, lifecycle rules, and failure modes.
