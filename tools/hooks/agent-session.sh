#!/usr/bin/env bash
set -euo pipefail

# Polling/wake hook for external coding-agent sessions.
# Starts disabled by default; set SPARK_IGNITION_AGENT_SESSION_HOOK=1 to enable.
# Supports --dry-run (or HATCH_HOOK_DRY_RUN=1) and never closes, continues, or
# acknowledges a session on its own.

DRY_RUN="${HATCH_HOOK_DRY_RUN:-0}"
for arg in "$@"; do
  case "$arg" in
    --dry-run)
      DRY_RUN=1
      ;;
    *)
      printf 'error: unknown argument: %s\n' "$arg" >&2
      exit 2
      ;;
  esac
done

HAS_RUNTIME=0
if [ -n "${HATCH_HOOK_RUNTIME:-}" ] && [ -r "${HATCH_HOOK_RUNTIME}" ]; then
  # shellcheck source=/dev/null
  source "$HATCH_HOOK_RUNTIME"
  HAS_RUNTIME=1
fi

emit_silent() {
  local msg="$1"
  local data="$2"
  if [ "$HAS_RUNTIME" = "1" ]; then
    silent "$msg" "$data"
  else
    printf 'SILENT: %s\n' "$msg"
  fi
}

emit_log() {
  local event="$1"
  local data="$2"
  if [ "$HAS_RUNTIME" = "1" ]; then
    log "$event" "$data"
  fi
}

emit_wake() {
  local msg="$1"
  local data="$2"
  if [ "$HAS_RUNTIME" = "1" ]; then
    wake "$msg" "$data"
  else
    printf 'WAKE: %s %s\n' "$msg" "$data"
  fi
}

if [ "${SPARK_IGNITION_AGENT_SESSION_HOOK:-0}" != "1" ]; then
  emit_silent "agent-session hook disabled" '{"enabled":false}'
  exit 0
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="${SPARK_IGNITION_AGENT_SESSION_TOOL:-$SCRIPT_DIR/../agent-session/agent_session.py}"

if [ ! -f "$TOOL" ]; then
  emit_log "tool-missing" '{"tool":"agent_session.py"}'
  emit_wake "agent-session tool missing" '{"tool":"agent_session.py"}'
  exit 0
fi

ARGS=(check-wake --json)
if [ "$DRY_RUN" = "1" ]; then
  ARGS+=(--dry-run)
fi

set +e
OUTPUT="$(python3 "$TOOL" "${ARGS[@]}" 2>&1)"
RC=$?
set -e

case "$RC" in
  0)
    emit_silent "no agent-session wakes pending" '{"pending":0}'
    exit 0
    ;;
  10)
    emit_log "wake-pending" "$OUTPUT"
    emit_wake "agent-session needs attention" "$OUTPUT"
    exit 0
    ;;
  *)
    emit_log "check-error" "{\"rc\":$RC}"
    emit_wake "agent-session check-wake failed" "{\"rc\":$RC}"
    exit 0
    ;;
esac
