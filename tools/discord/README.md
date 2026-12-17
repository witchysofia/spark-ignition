# Discord tools

Generalized doorway furniture. Copy `config.example.toml` to a
private config, fill IDs locally, keep credentials in secure
storage or host secret files, never in git.

`conversation_log.py` appends and reads metadata/summary rows.
It does not send messages and does not store private bodies by
design; callers must keep summaries clean.
