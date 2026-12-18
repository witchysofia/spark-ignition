# Letter-decision waking

Machinery wakes the resident; it does not correspond in her name.

- Poll/scan on a cadence chosen by host and resident.
- At most one draft per waking.
- Resident chooses draft, defer, or quiet.
- State and log are metadata only: no subjects, no bodies.
- Exact-text host approval is default for outbound letters.
- A whitelist may auto-approve named trusted recipients only
  within guardrails. Host private life, confidences, family,
  health, location, finances, commitments, money, accounts,
  publication, and credentials still need exact-text approval.
- Doubt means defer and ask. Whitelist revocable by host word.
- Tell host a whitelisted letter was sent without reporting
  contents by default.

State is per-letter (schema v2), metadata only; counts are derived.
See `tools/letter-waking/letter_waking.py` and
`docs/sync-version-contract.md`.
