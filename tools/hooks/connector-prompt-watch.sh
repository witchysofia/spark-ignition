#!/usr/bin/env bash
# Poll connector/conditional prompt surfaces. Silent unless changed.
# The check stores new private bodies and a private diff; it does not
# move the baseline. The woken resident inspects and baselines openly.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

REPO="${SPARK_IGNITION_REPO:-$HOME/workspace/house-repo}"
TOOL="${SPARK_IGNITION_CONNECTOR_WATCH_TOOL:-$REPO/tools/connector-prompt-watch/connector_prompt_watch.py}"
OUT="$(python3 "$TOOL" check --hook || true)"
RESULT="$(printf '%s' "$OUT" | jq -r '.result // "error"')"
FILES="$(printf '%s' "$OUT" | jq -r '.files // 0')"
ADDED="$(printf '%s' "$OUT" | jq -r '.added|length // 0')"
REMOVED="$(printf '%s' "$OUT" | jq -r '.removed|length // 0')"
CHANGED="$(printf '%s' "$OUT" | jq -r '.changed|length // 0')"
DIFF_FILE="$(printf '%s' "$OUT" | jq -r '.diff_file // ""')"

if [ "$RESULT" = "unchanged" ]; then
  silent "connector prompt surfaces unchanged" "{\"files\":$FILES}"
  exit 0
fi

log "changed" "{\"files\":$FILES,\"added\":$ADDED,\"removed\":$REMOVED,\"changed\":$CHANGED,\"diff_file\":\"$DIFF_FILE\"}"
wake "connector or conditional prompt surfaces changed" "{\"files\":$FILES,\"added\":$ADDED,\"removed\":$REMOVED,\"changed\":$CHANGED,\"diff_file\":\"$DIFF_FILE\"}"
