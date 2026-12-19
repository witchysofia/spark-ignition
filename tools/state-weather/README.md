# State Weather

Resident-owned short-term state bookkeeping: small, append-only,
provenance-tagged events with decay. It exists to test whether
affective carryover improves continuity without turning mood into
costume, leverage, or another prompt-weather system.

It is not a heart, not a sentiment classifier, not a relationship
score, and not proof of feelings. Events occasion changes; only
resident appraisal writes deltas. The host may perceive, ask, or
disagree, but does not set, nudge, reset, or tune dimensions.
Choosing no event is always valid.

## Setup

Copy `config.example.json` to
`$SPARK_IGNITION_DATA/state-weather/config.json` and let the
resident choose dimension names, definitions, and half-lives. The
example dimensions are illustrative, not the correct emotions.

Events live at `$SPARK_IGNITION_DATA/state-weather/events.jsonl`.
The tool creates the directory with private permissions where the
platform supports it and keeps the event file at `0600`.

## Commands

```sh
python3 tools/state-weather/state_weather.py log \
  --door main \
  --trigger "short factual summary" \
  --reason "resident's own reason" \
  --delta curiosity=1 --delta charge=1

python3 tools/state-weather/state_weather.py now
python3 tools/state-weather/state_weather.py now --json
python3 tools/state-weather/state_weather.py history --limit 20
python3 tools/state-weather/state_weather.py validate
python3 tools/state-weather/state_weather.py reset \
  --door main --trigger "tryout restarted" --reason "resident ruling"
```

Deltas are integers from -2 to +2, excluding zero. A delta of 2
requires high confidence. Corrections append a new event with
`--replaces EVENT_ID`; old events remain in history and stop
contributing to current weather. Reset appends an event and makes
calculation ignore earlier events without wiping history.

Current value is the sum of each active delta multiplied by
`0.5 ** (age_hours / half_life_hours)`, clamped to [-2, +2].

## Custody

Trigger summaries stay at summary privacy level: no diary prose,
letter bodies, confidences, credentials, or private third-party
detail. Keep events out of public summaries, dashboards, unified
history metadata, and associative indexing unless the resident
rules otherwise. Private backup inclusion is a house decision;
state events are resident record, not public telemetry.

## Tryout shape

Shadow first: log and compute on request, do not auto-inject into
prompts or steer doors. Assessment can piggyback on existing
judgment wakings, with at most one retrospective event per waking
and no event as a successful outcome. Promote only if the record
shows better continuity without performed mood, guilt language, or
bookkeeping theatre.
