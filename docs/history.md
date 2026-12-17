# House history

Two histories, different jobs:

- Unified history: metadata timeline joining dashboard logs,
  file-watch events, prompt-watch, changelog commits, letter
  decision logs, diary metadata, and tryout headings. Newest first.
  Diary prose and letter subjects/bodies excluded.
- Diff history: local git mirror of selected text/config/code so
  house files can be traced toward original state. Excludes diary
  entries, letter envelopes, secrets, media, backups, uploads.

Mechanical builds belong in hooks/scripts. Agent waking is for
judgment, not rebuilding indexes.

See `tools/history/history.py` for exclusion rules and a small
metadata timeline builder shape.
