#!/usr/bin/env bash
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
# EXAMPLE Muse hook: poll absence watch every 5 minutes.
# Silent while critical files present/tombstoned; wake on EVENT.
DATA="${SPARK_IGNITION_DATA:-$HOME/workspace/house-repo/data}"
TOOL="${SPARK_IGNITION_TOOLS:-$HOME/workspace/house-repo/tools}/absence-watch/absence_watch.py"
set +e
OUT="$(SPARK_IGNITION_DATA="$DATA" python3 "$TOOL" check 2>&1)"
CODE=$?
set -e
if [ "$CODE" -eq 2 ]; then
  log "absence" '{}'
  wake "critical file missing: $OUT" '{}'
elif [ "$CODE" -ne 0 ]; then
  log "absence-error" '{}'
  wake "absence watch failed: $OUT" '{}'
else
  silent "critical files present" '{}'
fi
