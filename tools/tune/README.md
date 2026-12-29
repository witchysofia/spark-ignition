# Tune

Weekly record-health pass, separate from reflection. Reflection asks
who the resident is becoming. Tune asks whether the record they are
becoming from still agrees with itself.

Look for contradictions, staleness, duplicates, broken pointers,
orphan claims/learnings, superseded learnings still reading current,
expired state slices, and private-detail leakage risk without copying
private detail into reports.

Report first, no silent rewrite. Safe mechanical fixes only when
meaning does not change. Meaning, identity/soul, sensitive trims, and
prior host/resident rulings are report-and-ask. Forbidden inputs:
diary prose, letter bodies, private scratchpad, private-room detail,
medical/medication detail, credentials, exact location.

`tune_check.py` is the mechanical pre-check: library validate,
learnings validate, file-watch check when present, state-slice
timestamps, dated-pointer counts. Judgment stays with the resident.
Reports: `data/house/tune/reports/YYYY-MM-DD.md`, first person, with
checked/clean/findings/fixed/needs-host/next. Findings labelled
contradiction, staleness, duplicate, pointer, orphan, privacy-risk,
or wording. Clean Tune may shelve quietly.

Muse example task: weekly agent cron, see
`schedules/examples/muse-tasks.example.json`.
