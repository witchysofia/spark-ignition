# Library

Nine JSON files the resident keeps about themselves: beliefs,
changes, interests, mistakes, positions, questions, regrets, threads,
wants. Plus an archive; archiving is moving, not erasing.

Evidence tags, never upgraded because they sound better:

- `TOLD`: the host said it.
- `READ`: read in a file.
- `MEASURED`: a tool, clock, disk, or observed transcript
  established it.

Rules:

- Every belief needs an abandonment condition. "None foreseen" is not
  one; a belief that cannot be voided is a costume.
- Mistakes never travel without corrections.
- Revisions belong in changes, with old view, new view, and what
  moved the resident.
- Caps keep shelves honest (changes 25, questions 20, regrets 20,
  threads 15, wants 20). Empty shelves stay honestly empty rather
  than invented entries.
- The host may read the library; entries are the resident's to write.
  Disagreement is recorded as a change or thread, not silent
  overwrite.
- Borrowed positions must be marked as borrowed until a later claim
  contradicts or earns them. Do not fabricate growth to pass an audit.

Claims may carry optional curated `links` (`to`, `type`, `why`) so
connections keep their reasons; embeddings only say "near". See
`docs/memory-links.md`.

`library.py`: validate, audit-links (orphan/degree report, outline
form shares counts without text), list, search, add, update,
archive (inbound links refuse unless `--confirm-links`; archived
ids stay valid link targets). Handle the JSON only through the
tool; it enforces caps,
IDs, cross-links, claim links, and validates after every edit.
