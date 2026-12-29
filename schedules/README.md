# Declarative schedules

Schedules are furniture. Review them like code.

Economy rules:
- Mechanical checks run as scripts or hooks.
- Agent waking is reserved for judgment.
- Silent success for plumbing; report failures.
- Nothing is a valid leisure/reach-out outcome.
- Avoid same-minute pileups.
- Disabled historical jobs stay named so they are not revived by
  accident.

See `manifest.example.json`.

Muse-specific shapes (agent crons, polling hooks, side-chat delivery)
are examples only: `manifest.example.json` and
`examples/muse-tasks.example.json`. Copy intent, replace rooms,
cadences, and owners locally; never commit live ids or credentials.
Hooks start disabled and are dry-run first.
