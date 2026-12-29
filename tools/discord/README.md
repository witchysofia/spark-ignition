# Discord tools

Generalized doorway furniture. Copy `config.example.toml` to a
private config, fill IDs locally, keep credentials in secure
storage or host secret files, never in git.

`conversation_log.py` appends and reads metadata/summary rows.
It does not send messages and does not store private bodies by
design; callers must keep summaries clean.

`pending_inbox.py` is generalized pure logic for a gateway daemon:
pending-review DM inbox (stranger DMs queue metadata + capped preview,
never wake, scheduled review counts only, promote/ignore/block/keep)
and gate-ticket matching (narrow guild/parent/name/topic pattern,
temporary whitelist, new match wakes once, close stops matching).
No credentials, no sending.
