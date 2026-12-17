#!/usr/bin/env bash
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

# Compare watched standing files against the ledger hashes.
# Silent while unchanged; wake on any change or missing file.
# The ledger lives in the house; agreed changes re-baseline it
# after talk, so a wake means an edit that skipped conversation.

LEDGER="${SPARK_IGNITION_DATA:-$HOME/workspace/house-repo/data}/file-watch/ledger.json"

if [ ! -f "$LEDGER" ]; then
  log "no-ledger" '{}'
  wake "file-watch ledger missing" '{}'
  exit 0
fi

CHANGED=""
MISSING=""
for name in SOUL.md IDENTITY.md MEMORY.md USER.md AGENTS.md; do
  if [ ! -f "$HOME/$name" ]; then
    MISSING="$MISSING $name"
    continue
  fi
  EXPECTED="$(python3 -c "import json,sys; print(json.load(open('$LEDGER'))['files'].get('$name',{}).get('sha256',''))")"
  CURRENT="$(sha256sum "$HOME/$name" | awk '{print $1}')"
  if [ "$CURRENT" != "$EXPECTED" ]; then
    CHANGED="$CHANGED $name"
  fi
done

if [ -n "$MISSING" ]; then
  log "missing" "{\"files\":\"$MISSING\"}"
  wake "watched file missing" "{\"files\":\"$MISSING\"}"
  exit 0
fi

if [ -n "$CHANGED" ]; then
  log "changed" "{\"files\":\"$CHANGED\"}"
  wake "watched file changed outside conversation" "{\"files\":\"$CHANGED\"}"
  exit 0
fi

silent "watched files match ledger" '{}'
