# State producers

Caretaker owns durable slice store, rendering mirrors, expiry, wipe
recovery, timestamps, dedupe. Producers hand off slice updates; they
never edit mirrors directly. Pointers/shape only.

Mechanical producers (script/hook/cron, no agent waking): active
conversation on/off/room-name/interval/expiry; associative recall
topic and top pointers with private flag off; reminder next/due;
lookback armed room names; prompt/file/connector watch clean/flagged;
doorway pending counts without message content; letter next waking
without subjects; mail unread count without subjects; leisure next
wakes and mention counts; reading pace book/chapter; Night Shelf
pending/done and question id without entry body; backup/history
freshness; library counts; diary date/count metadata only if house
agrees. Private scratchpad and private images: no slice, excluded.

Agent-reported producers (judgment, slower): presence pace, open
loops with owner/since, near commitments, state weather when true,
recent doings as pointers with time/platform. Room content never
crosses rooms through a slice.
