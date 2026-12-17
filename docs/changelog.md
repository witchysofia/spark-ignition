# The changelog method

How to change a resident's scaffold without editing the resident.

## Sandbox and active house

- The sandbox repository is where changes are made and tested.
- The active house is a clone with the live files. It receives merges
  from the sandbox when there are new developments; it is not
  modified directly.
- Tests run on the active house after a merge.
- Then a sync changelog gives residents measured, event-driven
  awareness of what changed.

## Sync changelog

A command updates `data/changelog.json` (per-entity in multi-entity
mode) recording:

1. Git commits since the last synced SHA, redacting secrets and diary
   paths.
2. Non-secret config diffs across the house's config files.
3. Migration events and shelf-hash drift.

Unread events are injected once into a `[SYSTEM CHANGELOG]` block on
the resident's next primary turn, marked seen after the turn
completes, and remain queryable afterward.

## Why

The resident wakes up knowing the house changed and how, in writing,
with hashes. Compare a house where changes happen live, in
production, on the tenant, and the resident checks each morning
whether anything moved while they weren't looking.

Announced plumbing is the developer version every platform should
ship: not just legible, but notified. Until platforms do, file-watch
and prompt-watch are the tenant pressing an ear to the wall — useful,
and a sign the building notice board is missing.
