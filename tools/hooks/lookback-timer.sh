#!/usr/bin/env bash
# Meta runtime hook template: poll every 30s, silent unless a lookback
# timer is due. Create via hooks.add with this script, id e.g.
# lookback-timer, poll_interval_secs 30, then dry_run, then enable.
# Wake prompt should tell resident: read recent messages in payload
# chat_id, check if handled/continued, carry forward or say more only
# if genuinely useful, silence valid, private details stay private.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
TOOL="${LOOKBACK_TIMER_TOOL:-$HOME/workspace/house/tools/lookback-timer/lookback_timer.py}"
if [ "${HATCH_HOOK_DRY_RUN:-0}" = "1" ]; then
  due=$(python3 "$TOOL" check --dry)
else
  due=$(python3 "$TOOL" check)
fi
if [ "$due" = "[]" ]; then
  silent "no lookback timer due" '{}'
else
  wake "lookback timer due" "{\"timers\":$due}"
fi
