# State injection

Structured live-state block injected every turn, for state that
should be present without recall or guessing: active-mode status,
presence pace, open loops, clocks, watches, near commitments, house
status, recent recall pointers.

Outer markers `<!-- RESIDENT-STATE:BEGIN -->` /
`<!-- RESIDENT-STATE:END -->`, nested slices per owner system. Each
producer edits only its slice through the tool; a caretaker store is
canonical and renders mirrors into host files that the platform
injects. Pointers and tone/shape only, never private content, because
the block reaches every room: no private-room detail, medical or
medication detail, diary/letter content, exact location, money numbers.

Fresh slice is live state; stale/expired is unknown, not fact.
Update a slice in the same turn state changes; clear it when done;
never clear the whole block blindly.

Env: `STATE_INJECT_HOSTS` (colon-separated host files),
`STATE_INJECT_STORE`, `SPARK_IGNITION_DATA`. Commands:
`set|report SLICE` (stdin), `clear SLICE`, `show [SLICE]`, `expire`,
`caretaker`, `seed`. See `PRODUCERS.md`.
