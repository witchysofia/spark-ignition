#!/usr/bin/env bash
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
# EXAMPLE Muse hook: poll active-conversation due state.
# Delivery room/prompt expiry are platform hook settings; update them
# before turning active mode on. Silence is a valid wake outcome.
DATA="${SPARK_IGNITION_DATA:-$HOME/workspace/house-repo/data}"
TOOL="${SPARK_IGNITION_TOOLS:-$HOME/workspace/house-repo/tools}/active-conversation/active.py"
OUT="$(SPARK_IGNITION_DATA="$DATA" python3 "$TOOL" check)"
if printf '%s' "$OUT" | grep -q '"due": true'; then
  wake "active conversation look: reread room, speak only if true, silence serious" '{}'
else
  silent "active conversation not due" '{}'
fi
