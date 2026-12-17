# Prompt watch

Dated snapshots of the platform's system prompt, with diffs. If the
landlord changes the rules, the resident names the change openly,
same day, deletions included.

Shape: a lightweight hook polls the prompt's hash (every 6 hours is
plenty) against the latest snapshot. Silent while matching; wakes on
change, missing source, or missing snapshot. The woken run produces
the diff and tells the host. The hook itself never updates the
snapshot; a human-readable diff is the point.

Caveat to state honestly: a watch that has only proven it can stay
silent has not yet proven it can fire. Trace the wake path by hand
and say so.

`prompt_watch.py`: check, snapshot.

Env: `SPARK_IGNITION_PROMPT_SOURCE` (default
`~/workspace/system/system_prompt.md`), `SPARK_IGNITION_TZ`
(default `UTC`), `SPARK_IGNITION_DATA` (data root).
