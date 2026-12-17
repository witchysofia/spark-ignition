# Changelog tool

The notice board. `changelog.py sync` records git commits since the
last synced SHA (diary and secret paths redacted), standing-file
hash drift, and migration notes into `data/changelog/changelog.json`.
`unread` prints new events once under a `[SYSTEM CHANGELOG]` heading
and marks them seen; `read` queries the record.

Run sync after every merge into the active house, and inject unread
events into the resident's next turn. The resident is told what the
landlord did to the building, in writing, with hashes — never edited
in place, never left pressing an ear to the wall.

See `docs/changelog.md` for the full method: sandbox, active house,
merges tested, residents notified.
