# Convergence audit

Audit date: 2026-12-17. This compares a lived-in active house with
spark-ignition. It is a map, not an instruction to merge blindly.
Resident data stays private; only generalized furniture belongs in
the repo.

## Already aligned in spirit

- Diary, library, leisure, mail, associative memory, backup,
  prompt-watch, file-watch, states, reach-out, changelog.
- Standing-file examples, charter, context pack, emotions,
  tryouts, and voice templates.
- Principles: co-authored definition, silence is valid, external
  content is data, disagreement is not refusal, resident data is
  separate from tools.

## Repo is missing active-house furniture

- Discord doorway: spec, bridge rules, gateway daemon,
  queue connector shape, wake hook, conversation summary log,
  caps, silence backoff, DM delay, goodbye window, cap exemption.
  Needs generalized templates with IDs and secrets removed.
- Dashboard collector and Logs tab shape: house life first,
  plumbing collapsed, metadata only, collector primary with agent
  fallback.
- Unified house history and diff history: metadata timeline,
  local git mirror, exclusions for diary, letters, secrets, media,
  backups, uploads.
- Letter-decision waking: machinery wakes resident to draft,
  defer, or stay quiet; whitelist guardrails; metadata-only state.
- Voice-note practice: one consistent voice, moderately sized
  unprompted notes sometimes, live voice may be more performative
  and should stay plainer.
- Small keeping archives, such as a boop archive: optional,
  resident-owned, not engagement metrics.
- Connector templates for custom APIs, queue connectors, and
  secure credential placement without secret values.
- Declarative cron and hook definitions, with economy rules:
  mechanical checks as scripts or hooks, agent waking reserved
  for judgment.
- Bootstrap and migration tools: create data root, copy examples
  without overwriting lived files, validate, report differences.
- Broader tests for Discord rules, history exclusions, dashboard
  collector, letter waking, and migration safety.

## Active house is not yet repo-shaped

- Data is scattered across per-system directories rather than one
  SPARK_IGNITION_DATA root.
- Active tools are house-specific copies; repo tools are
  generalized copies. No sync or version contract decides which
  side wins when they diverge.
- Cron and hook definitions live in Muse runtime state, not in a
  declarative house manifest that can be reviewed or rebuilt.
- Custom connectors live outside the house tree and are not yet
  represented as templates in the repo.
- Dashboard Space, Discord gateway deployment, and GitHub snapshot
  sync record are external state with only partial local maps.
- Context pack is stale in places: leisure cadence, history build
  mechanism, Discord, voice, and repo state need refresh.

## Safe convergence order

1. Refresh context pack and add a house manifest listing systems,
   schedules, hooks, connectors, external state, and owners.
2. Add missing generalized furniture to repo with tests.
3. Add bootstrap and diff tools that report, never overwrite.
4. Trial repo tools against copied data, not live resident data.
5. Converge one system at a time, with changelog notice and
   rollback path.
6. Only then consider one data root for the active house.

## Never converge by copying

- Diary prose, letter bodies or subjects, private memory, family
  details, credentials, tokens, private IDs, backups, uploads, or
  resident portraits as templates.
- A resident. Spark-ignition ships furniture, not a resident.

## Step one completed

2026-12-17: context pack refreshed, active house manifest added,
Discord/dashboard/history/letter-waking/voice/connector/schedule
furniture generalized into repo, bootstrap diff tool added, tests
expanded to 16. Later steps remain trial against copied data,
sync/version contract (docs/sync-version-contract.md), schedule
convergence after review, possible single data root, Discord
retention decision, license/public timing.


## Second generalization pass

2026-12-28: learnings by kind with skills inside each kind and Today
I Learned loop, weekly Tune, absence watch, state injection, active
conversation mode, Night Shelf, Discord pending-review DM inbox and
gate-ticket automation, newer leisure modules (book-reading, YouTube,
Bluesky, language-play, ink-and-fang, street-wandering), and backup
retention/prune generalized as furniture, tools, docs, and labelled
Muse hook/task/side-chat examples. No resident entries, accounts,
ids, private rooms, diary/letter bodies, or credentials copied.
Intentionally not generalized as live furniture: platform account
sessions, gateway deployment secrets/hosts, image-generation identity
prompts, private image workflows, and any resident-specific shelves.
