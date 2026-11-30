"""Offline JSON interface. Never connects to HA or Telegram."""

import argparse
import json
import sys

from .core import Observation, Source, evaluate, route
from .contracts import schema, validate


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate JSON key")
        value[key] = item
    return value


def invalid_constant(_value):
    raise ValueError("invalid JSON constant")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["evaluate", "route", "schema"])
    parser.add_argument("--contract", choices=["evaluate", "route", "snapshot"], default="evaluate")
    args = parser.parse_args()
    try:
        if args.operation == "schema":
            print(json.dumps(schema(args.contract), sort_keys=True))
            return 0
        data = json.load(sys.stdin, object_pairs_hook=unique_object, parse_constant=invalid_constant)
        validate(args.operation, data)
        data.pop("schema_version", None)
        if args.operation == "evaluate":
            data["sources"] = [Source(**s) for s in data["sources"]]
            data["observations"] = [Observation(**o) for o in data["observations"]]
            result = evaluate(**data)
        else:
            result = route(**data)
        print(json.dumps(result, sort_keys=True))
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
        # Do not echo private configuration or payloads in errors.
        print("Invalid input; check the documented schema locally.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
