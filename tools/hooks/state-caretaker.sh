#!/usr/bin/env bash
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
# EXAMPLE Muse hook: expire/render state slices, re-add wiped mirrors.
# Silent on success; wake only on breakage.
DATA="${SPARK_IGNITION_DATA:-$HOME/workspace/house-repo/data}"
TOOL="${SPARK_IGNITION_TOOLS:-$HOME/workspace/house-repo/tools}/state-inject/state_inject.py"
if SPARK_IGNITION_DATA="$DATA" python3 "$TOOL" caretaker >/dev/null 2>&1; then
  silent "state caretaker ok" '{}'
else
  wake "state caretaker failed" '{}'
fi
