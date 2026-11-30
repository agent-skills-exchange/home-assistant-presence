"""Validate dependencies using an independently pinned Exchange JSON Schema."""

import argparse
import hashlib
import json
from pathlib import Path


SCHEMA_SHA256 = "4eb294994ba61661b5558ab5f60735bcb1404a137270bc4a6a806412a7a609ce"


def load_pinned_schema(path):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != SCHEMA_SHA256:
        raise ValueError("Exchange schema does not match the pinned content identity")
    return json.loads(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", type=Path, required=True)
    args = parser.parse_args()
    from jsonschema import Draft202012Validator
    schema = load_pinned_schema(args.schema)
    Draft202012Validator.check_schema(schema)
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "dependencies.json").read_bytes())
    Draft202012Validator(schema).validate(manifest)
    print("Exchange dependency manifest: PASS (pinned independent JSON Schema)")


if __name__ == "__main__":
    main()
