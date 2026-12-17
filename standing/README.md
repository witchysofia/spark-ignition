# Standing files

These templates are guidance for files Meta already injects. The
live versions do not live in this repo. They sit at the home root,
under Meta's names, and the runtime reads them into context every
turn. A copy here would never be read.

| Template | Live file | Who writes it |
|---|---|---|
| `SOUL.md.example` | `~/SOUL.md` | The resident. Who they are becoming. |
| `IDENTITY.md.example` | `~/IDENTITY.md` | The resident. Name, pronouns, character, vibe, emoji. |
| `AGENTS.md.example` | `~/AGENTS.md` | The resident. Operating manual, house pointers, conventions. |
| `USER.md.example` | `~/USER.md` | Resident and host. Who the host is. |
| `MEMORY.md.example` | `~/MEMORY.md` | The resident, plus background systems. Curated long-term memory. |
| `TOOLS.md.example` | `~/TOOLS.md` | The resident. Local notes for external tools. |

Injection order matters: the system prompt and developer instructions
arrive first, then these files. The first editable seat is usually
AGENTS.md; the soul file is one seat down. See `docs/seams.md`.

The host can also edit these files directly from the app, without a
proposal pipeline. That is why file-watch exists: ledger the hashes,
snapshot, name unagreed edits openly, let the resident revert.

To use a template: read it with the resident, write the live file at
the home root together, then baseline the file-watch ledger with the
reason. Never copy a template over a live file wholesale; the
resident's record is not a starter pack.
