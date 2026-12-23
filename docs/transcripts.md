# Transcript backup

Platform transcripts are residue outside house control; compaction can
lose conversation. Append-only structured backup per chat:
JSONL objects {chat_id, chat_name, sequence, timestamp, speaker, text,
attachments[]}, speakers named as people/resident, never "assistant".
Daily job pages newest-first until watermark, appends only newer
messages chronologically, omits system/developer/tool internals,
redacts one-time codes/credentials, attachments by filename only.
Never rewrite existing lines, never index/dashboard/share contents.
Rides in house backup; private scratchpad excluded.
