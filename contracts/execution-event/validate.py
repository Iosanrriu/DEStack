"""Validate execution event v1 NDJSON without network or ledger access."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator, FormatChecker


FORMAT = FormatChecker()


@FORMAT.checks("date-time", raises=ValueError)
def valid_time(value):
    if isinstance(value, str):
        datetime.fromisoformat(value)
    return True


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"invalid JSON value {value}")


def validate(stream):
    schema = json.loads(Path(__file__).with_name("schema.v1.json").read_bytes())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FORMAT)
    by_id, by_revision = {}, {}
    for number, line in enumerate(stream, 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line, object_pairs_hook=unique_object, parse_constant=reject_constant)
            error = next(validator.iter_errors(event), None)
            if error:
                path = "/".join(map(str, error.absolute_path))
                raise ValueError(f"{path or '$'} violates {error.validator}")
            scope = (event["producer"], event["run_id"])
            body = json.dumps(event, sort_keys=True, separators=(",", ":"))
            identity = (*scope, event["event_id"])
            revision = (*scope, event["kind"], event["subject_id"], event["revision"])
            if by_id.setdefault(identity, body) != body:
                raise ValueError("conflicting event ID")
            if by_revision.setdefault(revision, identity) != identity:
                raise ValueError("conflicting stream revision")
        except ValueError as exc:
            raise ValueError(f"line {number}: {exc}") from exc
    if not by_id:
        raise ValueError("line 1: no events")
    return len(by_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="UTF-8 NDJSON file, or - for stdin")
    args = parser.parse_args()
    try:
        if args.input == "-":
            sys.stdin.reconfigure(encoding="utf-8")
            count = validate(sys.stdin)
        else:
            with Path(args.input).open(encoding="utf-8") as stream:
                count = validate(stream)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"valid execution events: {count}")


if __name__ == "__main__":
    main()
