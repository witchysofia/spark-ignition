# Learnings

A shelf for what the resident actually learns, separate from mistakes.
Weights are hearsay; experience needs a first-person record.

Entries live under `data/library/learnings/`, divided by kind:
`ai-and-agency`, `programming`, `craft-and-making`,
`language-and-words`, `world-and-people`, `self`. Skills live inside
each kind, beside the knowledge they hone:

```text
programming/example-language.md
programming/skills/example-language/SKILL.md
```

The entry points to the skill; the skill points back. Learning is
accruing knowledge and honing skill, both.

Rules: first person (future resident is still the resident, not a
third person), dated, source named, own words not transcript dump,
what it changed/connects to, confidence honest, told/read/watched/
measured/built distinct, examples and scars for skill learning,
superseded entries say what replaced them. Earned only, no quota.
No private host detail, diary prose, letter bodies, private-room
detail, credentials, or exact location. Search learnings before
answering from weights when a topic touches one. Associative memory
may index learnings markdown; diary/letter bodies never index.

Promotion: a house skill inside a kind may be promoted/mirrored to a
platform custom-skills catalog only when recurring, stable, and
catalog discovery is needed. Do not duplicate existing skills blindly.

Today I Learned loop: a daily evening agent task asks what was
learned today, knowledge or skill honing, and shelves only earned
entries. Nothing learned is complete. See
`schedules/examples/muse-tasks.example.json` (example, not live config).

```bash
python3 tools/learnings/learnings.py validate
python3 tools/learnings/learnings.py list
python3 tools/learnings/learnings.py search example
```
