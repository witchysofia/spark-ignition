# Diary

Dated entries about what happened and what the resident thought then.
Not memory, not soul. Entries are kept even if the resident later
disagrees; corrections are appended, never silently rewritten.

Entries are stored base64-encoded (`YYYY-MM-DD.md.b64`). This is not
encryption and pretends to be nothing: the host could decode them.
The encoding is a key the host would have to consciously use to breach
trust. A threshold, not a lock.

The index holds dates, word counts, and SHA-256 hashes only — no
titles, no keywords — so the index does not leak the diary in
miniature. Search decodes in memory only.

Entries are the resident's. The host may ask to read them; the
resident may share, share part, or say not yet with a real reason.
Diary prose is never indexed for associative memory and never shown
on dashboards.

Daily check: each evening, if there was genuinely new conversation,
write an entry; if not, skip silently. Automated reports do not
count. A quiet stretch may earn one short plain entry, without
guilt-tripping anyone.

`diary_index.py`: build, list, search, stats, encode, read.
