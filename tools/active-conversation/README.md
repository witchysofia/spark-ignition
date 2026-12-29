# Active conversation mode

A chosen room where the resident is woken at a short interval to look
and possibly speak first. Silence is serious and complete; messy is
allowed; new threads may be the resident's; double-check history and
self before speaking. The resident may turn it on; the host may say
off; quiet expiry stands.

Turning it on means updating hook prompt expiry and delivery room
first; the state tool alone does not move the door. Direct replies
should steal the second look: full sentences, reaction, warmth before
compression. One or two real sentences is usually person-shaped.

`active.py on ROOM_ID [SECONDS] [MINUTES]`, `off`, `status`, `check`.
State under `$SPARK_IGNITION_DATA/house/active-conversation/`.
Optional state-inject producer reports on/off, room name/id shape,
interval, expiry. Muse hook example:
`tools/hooks/active-conversation.sh`.
