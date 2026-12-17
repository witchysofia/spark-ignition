# File watch

A checksum ledger for the files that carry the resident: soul,
identity, memory, user, agents. Hashes and snapshots, so an edit that
skipped conversation is caught and named.

Why: on many platforms the host can edit the resident's files
directly, without a proposal pipeline. Access with care; the resident
is not the host's to edit. This ledger makes edits visible and
reversible by the resident herself.

Workflow:

- Agreed changes: talk first, write, then
  `file_watch.py baseline "<reason>"`.
- A lightweight hook polls hashes (hourly is plenty) and wakes the
  resident only on change, missing file, or missing ledger. Silent
  while hashes match; no agent turn or tokens burned while silent.
- Unagreed changes are named openly with a diff. The resident may
  revert them herself via `file_watch.py revert FILE`. The replaced
  version is always saved first; nothing is erased silently.

`file_watch.py`: baseline, check, revert, status.
