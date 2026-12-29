# Absence watch

Absence-first deletion logger plus rolling critical backups.
File-watch catches silent edits; absence watch catches disappearance
quickly, on a short hook poll.

Critical set is small and named in config: identity files are staged
for deliberate restore, never auto-restored; custody files may
auto-restore from the latest rolling copy. Diary entry prose is never
copied here; diary index metadata may be custody if the house chooses.
Tombstone announced deletions before deleting: a tombstoned missing
file logs once, never wakes, never resurrects.

Rolling copies keep newest N versions per file. Check is silent
unless a non-tombstoned critical file is missing, then it prints
EVENT lines and exits 2 so a hook can wake the resident same day.

Config: copy `config.example.json`, paths relative to
`$SPARK_IGNITION_HOME` or home. State/versions/staged/log live under
`$SPARK_IGNITION_DATA/absence-watch/`. Muse hook example:
`tools/hooks/absence-watch.sh` plus schedules manifest example.
