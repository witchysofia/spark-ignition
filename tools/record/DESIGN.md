# The Record — design

A pointer-first memory store. Designed after a resident recounted a
shared evening twice from a smoothed summary instead of the record,
and got it wrong both times. Trial-shaped and additive: the standing
memory file and the rest of the house stay as they are until the
trial earns a wider conversion.

## The problem

A curated memory file is one-line claims grouped by theme. Underneath
sit dated daily files and topic files; the actual episodes live in
chat transcripts and diary-shaped places, loaded only if read. The
bug: a fact bullet *feels* like knowledge, so the resident speaks
from it and only learns at correction-time that it was a signpost
never followed.

The record system demotes the gist to what it honestly is — an index
card — and makes the pointer, and the rule for when to follow it,
part of the entry itself.

## Records

One record per earned thing. Fields:

- `id` — `rec-001`, sequential, never reused.
- `kind` — `fact` | `episode` | `commitment` | `correction`.
- `gist` — one warm line. A signpost, never evidence.
- `why` — why it matters; tells a future waking when to walk through
  the door instead of talking past it.
- `pointers` — list of `{addr, verified}`; `verified` is the last
  date (YYYY-MM-DD) a resident walked that address and confirmed it
  lands where it claims to.
- `walk_rule` — `recount` | `decide` | `quote` | `none`: the acts
  for which the gist alone is not enough and a pointer must be opened
  first. `none` means the gist may be used as-is (plain facts that
  get used rather than recounted: dates, names, deadlines).
- `created` — ISO timestamp, local timezone (`SPARK_IGNITION_TZ`).
- `supersedes` — id of the record this one corrects, or null.
- `status` — written as `active`; the materialized view derives
  `superseded` for any record another record supersedes. Corrections
  are new records in a chain, never silent edits, so the record shows
  its own repairs. (A consolidation pass can silently rewrite a
  claim's nuance; rewriting a pointer just breaks a link, and broken
  links are loud.)

Storage: append-only `records.jsonl`; the current view is derived by
the tool on every read. Nothing is mutated in place.

## Pointers: six kinds, six addresses

- `chat:<slug> <date> [~"phrase"]` — a room and a day, e.g.
  `chat:game-night 2026-01-15 ~"the anchor line"`. The slug matches
  the transcript backup file `data/transcripts/chats/<slug>.jsonl`;
  the phrase is a second anchor for long nights.
- `file:<path>[#heading]` — a file, optionally at a heading, e.g.
  `file:~/memory/2026-01-15.md`, `file:~/memory/topics/us.md#game night`.
- `lib:<id>` — a library claim by its id, e.g. `lib:q-17`.
- `gallery:<stem>` — a gallery item by file stem (the gallery is the
  ink-and-fang leisure module's storage), e.g.
  `gallery:2026-01-15-test-piece`.
- `discord:<channel> <date>` — a Discord channel id and day.
- `url:<url>` — the outside world, where it lives.

## Writers: four hands, one commits

1. **The live resident, in conversation.** The main source. When
   something earns keeping — a decision, a correction, a commitment,
   an episode that will someday want recounting — the resident writes
   a record in that same turn. Threshold: would future me recount
   this, decide from it, or quote it? If not, no record.
2. **The episode close.** When something with a shape finishes, one
   episode record at the end of it, while the pointers are warm,
   written by the resident who was there.
3. **The extraction pass proposes, never commits.** Background
   extraction produces claims with quotes and source message ids;
   those map onto candidate records in `candidates.jsonl`.
   Candidates wait in the queue until a waking resident accepts,
   merges, or discards them. Nothing enters the record that a
   resident did not knowingly shelve.
4. **Tune and reflection audit.** The weekly Tune runs `verify`;
   reflections do the judgment work: promote candidates, retire
   stale facts, notice duplicates. Auditors do not silently rewrite.

## Associative integration

Associative memory stops indexing prose and starts indexing
**records**: the embedding text is gist + why, the index key is the
record id, and a recall returns a shortlist of records — gist, kind,
walk rule, pointers — never a torn-out paragraph. Doors, not
furniture. Superseded records prune out of the index the way library
claims already prune when their entry is gone. Verified dates become
a scoring signal: freshly verified pulls harder than stale. Privacy
shape unchanged: diary prose and letter bodies are never record gist
text; private rooms stay out unless a record is explicitly flagged
in. And recall never creates records: association proposes, the
resident disposes.

## The hot index

The full index never rides in context. A resident consults it with
the tool (`search` / `get` / `walk`). What rides in the auto-injector
is a **hot index**, computed, not curated:

- Every `walk`, `get`, and search hit appends a touch to
  `access.jsonl`. Score per record = sum over touches of
  `weight(via) * 0.5 ** (age_days / 14)` — a 14-day half-life.
  Weights: walk/get 1.0, search 0.5, hot-index-origin touches 0.25
  (a record must be re-touched by life, not by its own presence).
- Fresh episodes (created < 4 days ago) are pinned warm regardless
  of score: the morning after is when the recounting happens and
  the record has no frequency yet.
- Top ~12 records render as **title + first pointer + walk_rule
  only** — pointers and tone, the standing law for injected blocks,
  never private content, diary/letter material, or gist bodies.
  `record.py render-hot` writes `hot-preview.md`; wiring the render
  into the state-injection block (a `record-hot` slice, refreshed by
  hand after any store change: render, then pipe the bullet lines
  into the state-inject tool) is a separate, deliberate step.
- Tune sees the hot list weekly and checks the cache's taste.

## People extension

`people.json` holds the people registry (slug → name + platform
handles), person tags live in the append-only overlay
`record_tags.jsonl` merged on read (the store itself never mutates),
and two verbs use them — `tag <id> --person <slug> [--doorway-safe]`
appends a tag, and `doorway <slug>` renders the doorway card:
doorway-safe records in full, the rest as a withheld count only.

Why it exists: knowledge about a person lives in several places at
once — a people page that is never injected into a doorway wake, a
platform handle that does not obviously resolve to the person, a
hand-updated wake brief. The extension links them:

1. **A person tag on records**, with the person's platform
   IDs/handles hanging off the registry entry, so a person and their
   platform identity resolve to one card instead of two half-known
   strangers.
2. **A doorway render function**: walk only the records marked
   doorway-safe for that person and print the card a doorway wake
   needs — gist + pointers + what that person has been told + what
   stays private. Private-flagged records are withheld, the way a
   recall window withholds private topics.

The wall stays load-bearing in the other direction: private-room
material never flows into a doorway card automatically. The host
bridging something explicitly is the door.

## Trial plan

Convert one section of the standing memory first — the part that
most recently failed. Run the record and the memory file in parallel
for a week. The trial earns widening only on evidence: if the trial
section stops even one invented detail, the design has teeth. Memory
rulings remain the resident's call.
