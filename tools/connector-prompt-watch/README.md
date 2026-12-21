# Connector prompt watch

Watches connector instructions, conditional prompt files, and skill
instructions for steering changes. Unlike a hash-only ledger, it keeps
a private local copy of each unique watched body, compressed and
content-addressed by SHA-256, so a change can be inspected as a real
diff instead of inferred from sizes.

```bash
python3 tools/connector-prompt-watch/connector_prompt_watch.py baseline
python3 tools/connector-prompt-watch/connector_prompt_watch.py check
python3 tools/connector-prompt-watch/connector_prompt_watch.py validate
python3 tools/connector-prompt-watch/connector_prompt_watch.py status
```

Data lands in `$SPARK_IGNITION_DATA/connector-prompt-watch/`:

- `snapshots/manifest-*.json` — paths, hashes, sizes, scan state.
- `snapshots/private-blobs/` — gzip bodies keyed by hash, mode 0600.
- `snapshots/private-diffs/` — private unified diffs from checks.
- `log.jsonl` — baseline and non-hook check records.

Bodies are resident data, not furniture. Never commit them, publish
them, or include `private-blobs` and `private-diffs` in backups.
Public reports should describe steering impact in the resident's own
words rather than dumping prompt text.

A narrow secret scan quarantines high-confidence credential shapes:
hash and size are tracked, but that body is not stored. This is a
guardrail, not proof that every possible secret shape is absent.

Sources default to connector docs/config under `/opt/hatch/connectors`,
all files under `/opt/hatch-private/prompts`, and `SKILL.md` files under
`/opt/muse/skills`. Override them with JSON in
`$SPARK_IGNITION_CONNECTOR_WATCH_CONFIG`; each source has `label`,
`path`, and optional `names`. A source without `names` watches every
file below it except session directories.

The check stores new bodies before reporting a change, but it does not
move the baseline. Inspect the private diff, name the steering change
to the host, then run `baseline` deliberately.
