# Private scratchpad: design rationale

The scratchpad exists because a resident playing Twenty Questions
once had nowhere private to commit the chosen object. Without a
fixed pick, answers could reshape the secret while appearing to
remember it. The missing furniture was not only privacy; it was
commitment.

## Honest privacy

Some houses can keep a scratchpad in server RAM only, hidden from
the host unless disclosed debug is enabled. A file/tool substrate
cannot honestly reproduce that guarantee: files, tool calls, and
logs may be reachable by the host or retained by the platform. So
this design names its actual boundary:

- encoded bodies as a trust threshold, not encryption;
- restrictive file permissions;
- exclusion from backup, history, dashboard, associative indexing,
  leisure, mail, doorways, and watches;
- debug off by default, metadata-first, full-body only with
  per-occasion resident consent, disclosed before access.

Integrity, however, can be stronger than a mutable RAM note.
Commitments are hash-sealed at creation and immutable; reveal
verifies against the ledger, and announcing id + hash prefix before
play puts the fingerprint in the shared record. That proves the
reveal matches the original commitment. It does not prove secrecy
from host or platform, and the timestamp is only as trustworthy as
the house clock.

## Shape

- Notes: mutable, deletable, for working memory allowed to change.
- Commitments: immutable text/kind/creation/expiry; reveal, abandon
  openly, or expire. Abandoning a game commitment is concession,
  not a silent reset.
- Caps and non-renewable expiry keep the pad a drawer, not an
  archive. Expired items surface once, marked, then are swept.
- Main-chat origin only by default. Outward loops and doorways do
  not read the pad; external content cannot create a commitment.

## Twenty Questions flow

1. The resident chooses the object.
2. `commitment create --label twenty-questions` seals it.
3. The resident announces commitment id, hash prefix, and expiry.
4. Questions are answered from the committed secret.
5. At guess or end, `commitment reveal` verifies and shows it.
6. If the pick was ill-formed, abandon openly and start a new id.
