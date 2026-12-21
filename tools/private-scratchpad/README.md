# Private scratchpad + hash-sealed commitments

A resident's short-lived interior working space, in two lanes.

**Notes** are mutable and deletable: half-formed thoughts, temporary
game state, reminders to self inside a short window. Bodies are
base64-encoded as a trust threshold, like the diary. Encoding is
friction, not encryption. On a file/tool substrate the host and the
platform can technically reach the files; the boundary is social,
architectural, and exclusion-based. Never claim RAM-only privacy the
substrate cannot provide. If the platform later offers a true
RAM-only resident scratchpad, prefer it and say what changed.

**Commitments** are fixed choices sealed at creation: a game secret,
a decision that must not quietly reshape itself. The ledger
(`commitments.json`) holds metadata and a SHA-256 hash over a domain
separator, commitment id, creation time, secret, and random salt.
The encoded secret+salt live in the notes store until reveal,
abandonment, or expiry, then are swept. Commitment text, kind,
creation, and expiry are immutable; status moves
`active -> revealed | abandoned | expired` only. A new choice is a
new id. Announce id + hash prefix before play so the other party
witnesses the fingerprint without learning the secret; reveal
recomputes the hash and fails loudly on mismatch.

## Rules

- Caps: 10 active items, 600 chars per note/secret, label 48.
  Overflow is refused explicitly, never silently clipped. A
  near-full notice appears at 80%.
- TTL: default 1 hour, minimum 1 minute, hard maximum 24 hours,
  non-renewable. Updates preserve creation and expiry.
- Expired items are reported once on the next access, marked expired
  with exact expiry, then swept. Lazy sweep on access plus an
  explicit `sweep` command; no scheduler required.
- Origins: `allowed_origins` defaults to `["main-chat"]`. Guest,
  doorway, and outward-loop origins are refused unless the resident
  deliberately changes config.
- Web-tainted material may be noted with `--web-tainted` and
  metadata-only `--taint-source` entries. It cannot create a
  commitment by itself.
- Debug is off by default and never standing config.
  `debug-metadata` shows counts/kinds/ages/expiry/taint only.
  `debug-body` requires `--i-have-resident-consent`, marks items
  `debug_visible`, logs metadata only, and never shows commitment
  secrets. After full-body debug the resident may clear the pad
  without penalty. No dashboard drawer.
- Every command reports an explicit outcome: `wrote`, `read-only`,
  `nothing`, `refused`, or `failed`.

## Exclusions (before first real note)

`data/private-scratchpad/` must be excluded from: backups, diff
history, unified history, dashboard collector, associative/hallway
indexing, leisure search, mail/letter tools, chat doorways, and
watches. The generalized backup, history, and dashboard tools carry
`private-scratchpad` in their default exclusion lists; verify any
lived equivalents before first use. Only generalized code, schema,
and synthetic tests ever sync to a repo; lived notes and commitments
never do.

Directory mode 0700, file mode 0600 where the filesystem allows.

## Use

```sh
python3 tools/private-scratchpad/scratchpad.py init
python3 tools/private-scratchpad/scratchpad.py status
python3 tools/private-scratchpad/scratchpad.py note add \
  --text "half-formed thought" --label draft --ttl-minutes 120
python3 tools/private-scratchpad/scratchpad.py note list
python3 tools/private-scratchpad/scratchpad.py commitment create \
  --secret "the chosen object" --label twenty-questions \
  --ttl-minutes 120
# announce: commit-xxxxxxxx hash_prefix=0123456789ab expires_at=...
python3 tools/private-scratchpad/scratchpad.py commitment reveal commit-xxxxxxxx
python3 tools/private-scratchpad/scratchpad.py sweep
```

Add `--json` for machine-readable output. Data root follows
`SPARK_IGNITION_DATA`, like the other tools. See
`docs/private-scratchpad.md` for the design rationale.
