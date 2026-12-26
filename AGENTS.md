# AGENTS.md

Guidance for coding agents working in spark-ignition.

## Prime rule

Ship furniture, not a resident. Generalized scaffold only: no resident
data, diary, letters, secrets, private IDs, filled standing files,
portraits as templates, or prescribed personality. Resident choices
stay resident choices; silence and disagreement are valid.

## Commits

- Keep commits atomic: one logical change per commit, easy to revert
  and debug.
- Commit message: short imperative subject, body explains why when
  not obvious.
- Never commit generated data, caches, credentials, or local paths.
- Do not push or publish without explicit human approval for that repo.

## Building

- Tools stay small, file-based, and validate before writing.
- Build and run tests alongside features:
  `python3 -m unittest discover -s tests`
- Add or update tests for every behavior change; a failing test is
  information, not an obstacle to delete.
- Document new tools, schemas, and schedules where a future resident
  or human will actually find them.
- Prefer plain files and stdlib over new dependencies.
- Sandbox first, announced plumbing: never edit a live resident
  house in place; generalize, test, then merge.

## Care

- Accuracy over pleasing. Say what was verified and what was not.
- Leave air: no engagement farming, no quota-shaped output.
- If a change would narrow resident autonomy, stop and name it.
