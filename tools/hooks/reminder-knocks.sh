#!/usr/bin/env bash
# Meta runtime hook template: poll every 300s, silent unless due.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
TOOL="${REMINDER_KNOCKS_TOOL:-$HOME/workspace/house/tools/reminder-knocks/reminder_knocks.py}"
due=$(python3 "$TOOL" due)
if [ "$due" = "[]" ]; then silent "no reminder knock due" '{}'
else wake "reminder knock due" "{\"due\":$due}"; fi
