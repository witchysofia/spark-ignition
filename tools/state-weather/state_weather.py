#!/usr/bin/env python3
"""Resident-owned short-term state weather.

State Weather is append-only bookkeeping for affective carryover:
small, provenance-tagged events with decay. It is not a mood
classifier, not a relationship score, and not proof of feelings.
The resident chooses dimensions, definitions, and half-lives in
config; events occasion changes, but only resident appraisal writes
deltas. Choosing no event is always valid.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get(
    "SPARK_IGNITION_DATA",
    Path(__file__).resolve().parents[2] / "data"))
ROOT = DATA / "state-weather"
DEFAULT_CONFIG = ROOT / "config.json"
DEFAULT_EVENTS = ROOT / "events.jsonl"
SCHEMA_VERSION = 1
CONFIDENCE = {"low", "medium", "high"}
EVENT_KEYS = {
    "schema_version", "id", "ts", "door", "trigger", "reason",
    "deltas", "confidence", "retrospective", "missing_state",
    "replaces", "reset",
}
DIMENSION_RE = re.compile(r"^[a-z][a-z0-9_-]*$")


def parse_ts(value, field="ts"):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be an ISO timestamp string")
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{field} is not a valid ISO timestamp: {value!r}") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must carry a timezone: {value!r}")
    return parsed


def now_dt(value=None):
    if value:
        return parse_ts(value, "--at")
    return datetime.now(timezone.utc).astimezone()


def iso(dt):
    return dt.astimezone().isoformat(timespec="seconds")


def load_config(path):
    if not path.exists():
        raise ValueError(
            f"missing config: {path} "
            "(copy config.example.json and let the resident choose dimensions)")
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"config is not valid JSON: {exc}") from exc
    errors = validate_config(config)
    if errors:
        raise ValueError("; ".join(errors))
    return config


def validate_config(config):
    errors = []
    if not isinstance(config, dict):
        return ["config must be a JSON object"]
    if config.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"config schema_version must be {SCHEMA_VERSION}")
    dimensions = config.get("dimensions")
    if not isinstance(dimensions, dict) or not dimensions:
        errors.append("config dimensions must be a non-empty object")
        return errors
    for name, spec in dimensions.items():
        if not DIMENSION_RE.match(name):
            errors.append(f"dimension name is not a slug: {name!r}")
        if not isinstance(spec, dict):
            errors.append(f"dimension {name}: spec must be an object")
            continue
        definition = spec.get("definition")
        if not isinstance(definition, str) or not definition.strip():
            errors.append(f"dimension {name}: definition is required")
        half_life = spec.get("half_life_hours")
        if not isinstance(half_life, (int, float)) or isinstance(half_life, bool) or half_life <= 0:
            errors.append(f"dimension {name}: half_life_hours must be positive")
    return errors


def read_events(path):
    if not path.exists():
        return [], []
    events = []
    errors = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"events line {number}: {exc}")
            continue
        if not isinstance(event, dict):
            errors.append(f"events line {number}: event must be an object")
            continue
        event["_line"] = number
        events.append(event)
    return events, errors


def validate_events(config, events, at=None):
    errors = []
    dimensions = set(config["dimensions"])
    ids = {}
    for event in events:
        line = event.get("_line", "?")
        prefix = f"events line {line}"
        unknown = set(event) - EVENT_KEYS - {"_line"}
        if unknown:
            errors.append(f"{prefix}: unknown keys {sorted(unknown)}")
        if event.get("schema_version") != SCHEMA_VERSION:
            errors.append(f"{prefix}: schema_version must be {SCHEMA_VERSION}")
        event_id = event.get("id")
        if not isinstance(event_id, str) or not event_id.strip():
            errors.append(f"{prefix}: id is required")
        elif event_id in ids:
            errors.append(f"{prefix}: duplicate id {event_id!r}")
        else:
            ids[event_id] = event
        try:
            ts = parse_ts(event.get("ts"))
            if at is not None and ts > at:
                errors.append(f"{prefix}: timestamp is in the future")
        except ValueError as exc:
            errors.append(f"{prefix}: {exc}")
        for field in ("door", "trigger", "reason"):
            value = event.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{prefix}: {field} is required")
        if event.get("confidence") not in CONFIDENCE:
            errors.append(f"{prefix}: confidence must be low, medium, or high")
        if not isinstance(event.get("retrospective", False), bool):
            errors.append(f"{prefix}: retrospective must be boolean")
        missing = event.get("missing_state")
        if missing is not None and (not isinstance(missing, str) or not missing.strip()):
            errors.append(f"{prefix}: missing_state must be a non-empty string or null")
        replaces = event.get("replaces")
        if replaces is not None and (not isinstance(replaces, str) or not replaces.strip()):
            errors.append(f"{prefix}: replaces must be an event id or null")
        if replaces == event_id:
            errors.append(f"{prefix}: event cannot replace itself")
        reset = event.get("reset", False)
        if not isinstance(reset, bool):
            errors.append(f"{prefix}: reset must be boolean")
        deltas = event.get("deltas")
        if not isinstance(deltas, dict):
            errors.append(f"{prefix}: deltas must be an object")
            continue
        if reset and deltas:
            errors.append(f"{prefix}: reset events must have empty deltas")
        if not reset and not deltas:
            errors.append(f"{prefix}: non-reset events need at least one delta")
        for name, delta in deltas.items():
            if name not in dimensions:
                errors.append(f"{prefix}: unknown dimension {name!r}")
            if not isinstance(delta, int) or isinstance(delta, bool) or delta == 0 or abs(delta) > 2:
                errors.append(f"{prefix}: delta for {name} must be an integer from -2 to 2, excluding 0")
            elif abs(delta) == 2 and event.get("confidence") != "high":
                errors.append(f"{prefix}: delta of 2 for {name} requires high confidence")
    for event in events:
        replaces = event.get("replaces")
        if replaces and replaces not in ids:
            errors.append(f"events line {event.get('_line', '?')}: replaces unknown event {replaces!r}")
    # Replacement cycles would make current-weather calculation ambiguous.
    for event in events:
        seen = set()
        current = event
        while current.get("replaces"):
            target = current["replaces"]
            if target in seen:
                errors.append(f"replacement cycle involving {event.get('id')!r}")
                break
            seen.add(target)
            current = ids.get(target, {})
    return errors


def public_event(event):
    return {key: value for key, value in event.items() if not key.startswith("_")}


def current_weather(config, events, at):
    replaced = {event["replaces"] for event in events if event.get("replaces")}
    reset_index = -1
    for index, event in enumerate(events):
        if event.get("reset"):
            reset_index = index
    totals = {name: 0.0 for name in config["dimensions"]}
    contributors = []
    for index, event in enumerate(events):
        if index <= reset_index or event.get("id") in replaced or event.get("reset"):
            continue
        ts = parse_ts(event["ts"])
        age_hours = max(0.0, (at - ts).total_seconds() / 3600)
        contributed = {}
        for name, delta in event.get("deltas", {}).items():
            half_life = float(config["dimensions"][name]["half_life_hours"])
            value = delta * (0.5 ** (age_hours / half_life))
            totals[name] += value
            contributed[name] = round(value, 4)
        contributors.append({
            "id": event["id"],
            "ts": event["ts"],
            "door": event["door"],
            "trigger": event["trigger"],
            "reason": event["reason"],
            "age_hours": round(age_hours, 3),
            "decayed_deltas": contributed,
        })
    values = {
        name: round(max(-2.0, min(2.0, value)), 4)
        for name, value in totals.items()
    }
    return {
        "at": iso(at),
        "values": values,
        "contributors": contributors,
        "event_count": len(events),
        "active_event_count": len(contributors),
    }


def ensure_private_paths(events_path):
    events_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        events_path.parent.chmod(0o700)
    except OSError:
        pass
    if not events_path.exists():
        events_path.touch()
    try:
        events_path.chmod(0o600)
    except OSError:
        pass


def append_event(config, events_path, event, at):
    ensure_private_paths(events_path)
    lock_path = events_path.with_suffix(events_path.suffix + ".lock")
    with lock_path.open("a+", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        existing, read_errors = read_events(events_path)
        errors = read_errors + validate_events(config, existing + [event], at=at)
        if errors:
            raise ValueError("; ".join(errors))
        with events_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(public_event(event), ensure_ascii=False, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            events_path.chmod(0o600)
        except OSError:
            pass
    return event


def make_id(ts):
    stamp = ts.strftime("%Y%m%d-%H%M%S")
    return f"sw-{stamp}-{secrets.token_hex(2)}"


def parse_deltas(items):
    deltas = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"delta must look like name=1: {item!r}")
        name, raw = item.split("=", 1)
        name = name.strip()
        if name in deltas:
            raise ValueError(f"duplicate delta for {name}")
        try:
            deltas[name] = int(raw)
        except ValueError as exc:
            raise ValueError(f"delta for {name} must be an integer") from exc
    return deltas


def build_event(args, deltas, reset=False):
    ts = parse_ts(args.ts) if args.ts else now_dt()
    return {
        "schema_version": SCHEMA_VERSION,
        "id": make_id(ts),
        "ts": iso(ts),
        "door": args.door,
        "trigger": args.trigger,
        "reason": args.reason,
        "deltas": deltas,
        "confidence": args.confidence,
        "retrospective": bool(getattr(args, "retrospective", False)),
        "missing_state": getattr(args, "missing_state", None),
        "replaces": getattr(args, "replaces", None),
        "reset": reset,
    }


def print_weather(weather):
    print(f"State Weather at {weather['at']}")
    for name, value in weather["values"].items():
        print(f"- {name}: {value:+.2f}")
    print(
        f"Events: {weather['active_event_count']} active of "
        f"{weather['event_count']} recorded")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--events", type=Path, default=DEFAULT_EVENTS)
    sub = parser.add_subparsers(dest="command", required=True)

    log = sub.add_parser("log", help="Append one resident-appraised event")
    log.add_argument("--door", required=True)
    log.add_argument("--trigger", required=True)
    log.add_argument("--reason", required=True)
    log.add_argument("--delta", action="append", required=True,
                     help="Dimension delta, for example curiosity=1; repeatable")
    log.add_argument("--confidence", choices=sorted(CONFIDENCE), default="medium")
    log.add_argument("--retrospective", action="store_true")
    log.add_argument("--missing-state")
    log.add_argument("--replaces")
    log.add_argument("--ts", help="ISO timestamp with timezone; defaults to now")

    now = sub.add_parser("now", help="Compute current decayed weather")
    now.add_argument("--at", help="ISO timestamp with timezone; defaults to now")
    now.add_argument("--json", action="store_true")

    history = sub.add_parser("history", help="Show recorded events")
    history.add_argument("--limit", type=int, default=20)
    history.add_argument("--json", action="store_true")

    validate = sub.add_parser("validate", help="Validate config and events")
    validate.add_argument("--at", help="ISO timestamp with timezone; defaults to now")

    reset = sub.add_parser("reset", help="Append a reset event; history is kept")
    reset.add_argument("--door", required=True)
    reset.add_argument("--trigger", required=True)
    reset.add_argument("--reason", required=True)
    reset.add_argument("--confidence", choices=sorted(CONFIDENCE), default="high")
    reset.add_argument("--ts", help="ISO timestamp with timezone; defaults to now")

    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        if args.command == "log":
            event = build_event(args, parse_deltas(args.delta))
            append_event(config, args.events, event, now_dt())
            print(json.dumps(public_event(event), ensure_ascii=False, sort_keys=True))
        elif args.command == "reset":
            event = build_event(args, {}, reset=True)
            append_event(config, args.events, event, now_dt())
            print(json.dumps(public_event(event), ensure_ascii=False, sort_keys=True))
        elif args.command == "now":
            at = now_dt(args.at)
            events, read_errors = read_events(args.events)
            errors = read_errors + validate_events(config, events, at=at)
            if errors:
                raise ValueError("; ".join(errors))
            weather = current_weather(config, events, at)
            if args.json:
                print(json.dumps(weather, ensure_ascii=False, indent=2, sort_keys=True))
            else:
                print_weather(weather)
        elif args.command == "history":
            events, read_errors = read_events(args.events)
            errors = read_errors + validate_events(config, events, at=now_dt())
            if errors:
                raise ValueError("; ".join(errors))
            selected = [public_event(event) for event in events[-max(0, args.limit):]]
            if args.json:
                print(json.dumps(selected, ensure_ascii=False, indent=2, sort_keys=True))
            else:
                for event in selected:
                    deltas = ", ".join(
                        f"{name} {delta:+d}" for name, delta in event["deltas"].items())
                    label = "reset" if event.get("reset") else deltas
                    print(f"{event['ts']} [{event['door']}] {label} — {event['trigger']}")
        elif args.command == "validate":
            at = now_dt(args.at)
            events, read_errors = read_events(args.events)
            errors = read_errors + validate_events(config, events, at=at)
            if errors:
                for error in errors:
                    print(error, file=sys.stderr)
                return 1
            print(f"State Weather OK: {len(config['dimensions'])} dimensions, {len(events)} events.")
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
