# Letter-decision waking

Metadata-only state/log helper. It records decisions, never letter
subjects or bodies.

State is per-letter (schema v2): sender, arrival, status
(undecided/drafted/deferred/quiet/sent), draft id, review date,
reason. Subjects and bodies are forbidden keys; validation rejects
them in state and log. Commands: scan, due, list, counts, decide,
log, whitelist, check-recipient, validate. Legacy aggregate state
still validates; counts are derived, never stored as truth.
