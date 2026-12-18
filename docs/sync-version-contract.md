# Sync and version contract

How a lived-in house and this repo stay in step without either one
silently overwriting the other. This contract was written after a
copied-data trial: most repo tools already spoke lived data, and the
mismatches were concrete (letter-waking state shape, backup include
list, hallway database). The rules below generalize from those.

## The one-sentence version

Behavior is discovered in the lived house, generalized into the
repo, tested there, and only then adopted back into the lived house
one system at a time, with a backup before and a rollback path
after. Data never syncs. Furniture does.

## What syncs, what never does

Syncs, after generalization and tests:

- Tool code and its command-line shape.
- State and log schemas (shapes, not contents).
- Templates, docs, schedules as declarative manifests, connector
  shapes without secret values.
- Test fixtures made of synthetic data.

Never syncs:

- Diary prose, letter bodies or subjects, private memory, family
  details, credentials, tokens, private IDs, backups, uploads,
  resident portraits as templates, conversation transcripts.
- A resident. The repo ships furniture, not a resident.
- Absolute local paths, host names, or account identifiers. Config
  examples use placeholders and relative paths.

## Sync direction

| Question | Winner | Why |
|---|---|---|
| What should this system do? | Lived house | Real use finds the real shape; a sketch in the repo is a hypothesis. |
| How is it written down and tested? | Repo | Generalization, synthetic fixtures, and tests are repo work. |
| Which copy runs tonight? | Lived house, until adoption | Adoption is a deliberate, reviewed step, never a side effect of a repo edit. |
| Config values (paths, recipients, cadences) | Local, always | Config is house data. The repo ships examples and defaults only. |
| State contents | Local, always | Only schemas travel. |

Concretely: when lived and repo tools diverge, first ask which side
learned something. A lived tool that grew per-item state teaches the
repo. A repo tool that gained validation, atomic writes, or a
dry-run teaches the lived house at adoption time. Neither side
wins by being newer; the side with evidence wins, and the evidence
is written into the changelog or convergence notes.

## Versioning

- Each system's persisted state carries an integer
  `schema_version` (JSON state) or a `meta` table row (SQLite).
  Absence of a version means version 1, the original shape.
- Readers accept the current version and the previous one.
  Writers write only the current version.
- A schema change that readers cannot accept is a breaking change:
  it needs a migration (below), a version bump, and a note in
  `docs/convergence.md`. Additive optional fields are not breaking.
- Derived values are not stored as truth. Counts, totals, and
  indexes are computed from per-item records; if a legacy aggregate
  must be kept during migration, it is preserved under a `legacy_`
  key for audit, never read as current state.
- Tool behavior changes that break a command line are announced the
  same way: old shape still validates, new shape is documented,
  removal waits one convergence cycle.
- The repo itself is versioned by git history. A house adopting
  repo furniture records which repo commit it adopted, per system,
  in its house manifest. "Latest" is not a version.

## Migration rules

1. **Backup first.** A light backup zip exists and is verified
   (manifest, size, hash) before any adoption touches lived data.
2. **Copied data before live data.** Repo tools run against copies
   mapped into a scratch data root. Diary entries are never decoded
   for a trial; letter bodies are not copied at all.
3. **Report before write.** Bootstrap, diff, and backup tools have
   a dry-run or report mode. A migration that cannot say what it
   will change does not run.
4. **Missing is loud.** A configured path that does not exist is
   reported by name. Silent skips are how a backup misses a whole
   system while looking successful. Strict mode fails instead.
5. **One system at a time.** Letter-waking, then backup, then
   hallway, then schedules. Each adoption is separately reviewable
   and separately reversible.
6. **Changelog notice.** The resident sees what changed in their
   house, in plain language, before or as it lands.
7. **Rollback path named in advance.** Previous tool copy kept,
   state file copied aside, schema readable by the old tool or a
   written downgrade step. If rollback is "restore the backup",
   say so before starting.

## The three trial mismatches, resolved as patterns

### Per-item state beats aggregate sketches

Letter-decision waking state is per-letter:
`letters: {<id>: {sender, arrived_at, status, draft_id,
review_after, reason, updated_at}}`, metadata only, forbidden keys
(subject, body, prose) rejected by validation. The repo's earlier
aggregate `{last_decision, counts}` validated nothing about any
actual letter and crashed on lived state. Pattern: when a system
decides about individual items, state is keyed by item; aggregates
are derived. Legacy aggregate state still validates and migrates
without inventing items.

### Backup include lists are config, not code

A backup tool that hardcodes one house's directory names will
silently miss another house's systems. The include list, media
extensions, media directories, and exclusions are configuration
with generalized defaults; home and data root are parameters; the
data root is always included; missing includes are reported.
Light backups exclude media bulk; full backups are manual only.
Pattern: anything house-shaped is config with an example file;
anything safety-shaped (secret exclusions, manifest hashes,
zip verification) is code.

### New furniture lands beside, not inside

Hallway memory (exchange summaries across doors, provenance by
door) is a separate database beside the main associative store,
with its own schema version, embedder record, decay, and shadow
log. It does not merge into the main store, and vectors from
different embedders are never mixed in one database. Pattern: a
new memory surface gets its own store and its own ruling; merging
stores is a later, explicit decision.

## Tests required before adoption

- Repo test suite green against a throwaway data root; no test
  touches a real house.
- Synthetic fixtures for each schema version the reader accepts,
  including the legacy shape.
- A copied-data trial for the specific system being adopted,
  with the trial note kept.
- Privacy scan of the repo diff: no names, locations, private IDs,
  secret-shaped strings, or absolute home paths.
- Backup dry-run diff reviewed when include lists change: what
  enters, what leaves, what is missing.
- Rollback rehearsed or at least read through: old tool against
  new state, or restore-from-backup steps written down.

## Adoption order

1. Backup configuration and dry-run (safety net first; it protects
   every later step).
2. Letter-waking per-letter tool (read-only validate against lived
   state first, then replace the tool; state shape unchanged).
3. Hallway tool beside the existing associative store (additive;
   nothing existing moves).
4. Declarative schedules and hooks from the house manifest, after
   review.
5. Single data root for the lived house, only when every system
   above is already speaking repo shapes. The data root move is
   the last step, not the first.

## Rollback, per system

- Backup: keep the previous tool and config; zips are dated and
  manifest-verified, so a bad new zip never replaces a good old one.
- Letter-waking: state shape is unchanged by adoption; the previous
  tool reads the same file. Copy state aside before first write
  with the new tool anyway.
- Hallway: delete or ignore the hallway database; the main
  associative store was never touched.
- Anything else: restore the pre-adoption backup into a scratch
  root, diff, and only then decide. Never restore over a live
  house blind.
