#!/usr/bin/env bash
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

SOURCE="${SPARK_IGNITION_PROMPT_SOURCE:-$HOME/workspace/system/system_prompt.md}"
SNAP_DIR="${SPARK_IGNITION_DATA:-$HOME/workspace/house-repo/data}/prompt-watch/snapshots"
STATE="$HOME/hooks/state/prompt-watch.sha256"

if [ ! -f "$SOURCE" ]; then
  log "source-missing" "{\"source\":\"workspace/system/system_prompt.md\"}"
  wake "system prompt source missing" "{\"source\":\"workspace/system/system_prompt.md\"}"
  exit 0
fi

CURRENT="$(sha256sum "$SOURCE" | awk '{print $1}')"
LATEST_SNAP="$(ls -1 "$SNAP_DIR"/system_prompt-*.md 2>/dev/null | sort | tail -n 1 || true)"

if [ -z "$LATEST_SNAP" ]; then
  log "no-snapshot" "{\"current\":\"$CURRENT\"}"
  wake "no prompt-watch snapshot exists" "{\"current\":\"$CURRENT\"}"
  exit 0
fi

SNAP_HASH="$(sha256sum "$LATEST_SNAP" | awk '{print $1}')"

if [ "$CURRENT" = "$SNAP_HASH" ]; then
  if [ "${HATCH_HOOK_DRY_RUN:-0}" != "1" ]; then
    printf '%s\n' "$CURRENT" > "$STATE"
  fi
  silent "system prompt unchanged" "{\"sha256\":\"$CURRENT\"}"
  exit 0
fi

# Changed: wake the agent to snapshot, diff, and tell the host.
# Do not update the snapshot here; the agent run owns that so the
# diff is produced and reported before the baseline moves.
LINES="$(wc -l < "$SOURCE" | tr -d ' ')"
log "changed" "{\"current\":\"$CURRENT\",\"snapshot\":\"$SNAP_HASH\",\"lines\":$LINES}"
wake "system prompt changed" "{\"current\":\"$CURRENT\",\"snapshot\":\"$SNAP_HASH\",\"lines\":$LINES}"
