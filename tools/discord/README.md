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

`discord_transcript_backup.py` backs up DM transcripts, DMs only:
channel IDs are discovered from the conversation log, history is
fetched read-only through a helper CLI named by
`SPARK_IGNITION_DISCORD_HELPER` (a command answering
`messages CHANNEL_ID --limit/--after/--before` with JSON), and
messages land as append-only JSONL under
`data/transcripts/discord-dms/` with watermarks in its `state.json`.
Attachments are recorded as filename/content_type/size only, never
URLs; text passes a conservative redaction for tokens and one-time
codes before it is written. The printed summary is counts and
metadata only. Transcripts are private residue: never share, index,
or surface their contents.
