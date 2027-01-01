"""Run the SQLite probe or check an independently collected JSON readback."""

import argparse
import json
from pathlib import Path
import sys

from .comparison import compare
from .sqlite_reference import read_sqlite


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON member {key!r}")
        result[key] = value
    return result


def encode_bytes(value):
    if isinstance(value, bytes):
        return value.hex()
    raise TypeError(f"Cannot encode {type(value).__name__}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    sqlite = commands.add_parser("sqlite", help="exercise the pinned local reference")
    sqlite.add_argument("--defect", choices=("offset-balances", "join-fanout"))
    sqlite.add_argument("--output", type=Path, help="write all observed rows as JSON")
    check = commands.add_parser("compare", help="check the normalized JSON envelope")
    check.add_argument("readback", type=Path)
    args = parser.parse_args(argv)

    if args.command == "sqlite":
        observed = read_sqlite(args.defect)
        if args.output is not None:
            args.output.write_text(
                json.dumps(observed, indent=2, sort_keys=True, default=encode_bytes) + "\n",
                encoding="utf-8",
            )
    else:
        try:
            observed = json.loads(args.readback.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
        except (OSError, ValueError) as error:
            print(f"Invalid readback: {error}", file=sys.stderr)
            return 2

    errors = compare(observed)
    if errors:
        print("FAIL")
        print("\n".join(errors))
        return 1
    print(f"PASS: {len(observed)} checkpoints match the frozen observations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
