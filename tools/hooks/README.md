# Hooks

Lightweight polling scripts: silent while nothing moves, wake the
resident only on change. No agent turn or tokens burned while silent.
Hooks carry no connector credentials.

- `prompt-watch.sh` — compares the system prompt's hash against the
  latest snapshot every few hours. Wakes on change, missing source,
  or missing snapshot. Never updates the snapshot itself; the woken
  run produces the diff and tells the host before the baseline moves.
- `connector-prompt-watch.sh` — polls connector instructions,
  conditional prompt files, and skill instructions. Silent unless
  changed. A check stores new private bodies and a private diff,
  but never moves the baseline itself.
- `file-watch.sh` — compares standing files against the ledger
  hourly. A wake means an edit that skipped conversation. The
  resident names it openly and may revert it herself.

- `lookback-timer.sh` — polls every 30s; silent unless a resident-set
  quiet-conversation lookback timer is due (see tools/lookback-timer).
  Wake prompt: reread named chat, carry forward/say more/silence.
- `reminder-knocks.sh` — polls every 300s; silent unless a
  resident-scheduled knock is due (see tools/reminder-knocks).

Hooks start disabled. Dry-run before enabling, and state the caveat
honestly: a hook that has only proven it can stay silent has not yet
proven it can fire. Trace the wake path by hand.
- `absence-watch.sh` — EXAMPLE, polls every 5m; silent while critical
  files present/tombstoned, wakes on disappearance EVENT.
- `active-conversation.sh` — EXAMPLE, polls due state for a chosen
  room; delivery/prompt expiry are hook settings, update before on.
- `state-caretaker.sh` — EXAMPLE, expires/renders state slices and
  re-adds wiped mirrors; silent unless breakage.
