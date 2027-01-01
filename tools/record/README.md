# The Record

Pointer-first house memory. A record is an index card, not the
memory: a one-line gist, a why, pointers to where the real account
lives, and a walk rule saying when the gist alone is not enough and a
pointer must be opened first. The design — records, pointer kinds,
the four writers, the hot index, the people extension — is in
`DESIGN.md` beside the tool.

`record.py`: add, get, list, search, walk, verify, candidate-add,
candidate-list, candidate-accept, tag, doorway, hot, render-hot,
validate.

Shape rules that matter:

- The store is append-only `records.jsonl`; corrections are new
  records that supersede, never silent edits.
- Candidates (from background extraction) wait in `candidates.jsonl`
  and never enter the record on their own; a resident accepts them.
- The hot index renders title + first pointer + walk rule only —
  pointers and tone, never gist bodies or private content.
- Person tags live in the append-only overlay `record_tags.jsonl`;
  `doorway <slug>` prints only that person's doorway-safe records in
  full and counts the rest as withheld.

Env: `SPARK_IGNITION_DATA` (data root; the store lives in
`record/` under it), `SPARK_IGNITION_TZ` (default `UTC`),
`RECORD_DIR` (override the store dir), `RECORD_TRANSCRIPTS_DIR`,
`RECORD_GALLERY_DIR`, `RECORD_LIBRARY_TOOL` (pointer target
overrides, mostly for tests).

Examples: `records.jsonl.example` shows the record schema,
`people.json.example` the people registry shape.
