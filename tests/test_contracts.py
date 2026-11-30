import copy
import json
from pathlib import Path
import unittest

from ha_presence.contracts import schema, validate
from ha_presence.cli import unique_object, invalid_constant


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.example = json.loads((Path(__file__).parents[1] / "examples/evaluate.json").read_text())

    def test_synthetic_example_valid(self):
        validate("evaluate", self.example)

    def test_unknown_fields_and_wrong_types_rejected(self):
        for edit in [lambda d: d.update(token="PRIVATE"),
                     lambda d: d["sources"][0].update(extra="PRIVATE"),
                     lambda d: d["sources"][0].update(max_age_seconds=True),
                     lambda d: d["sources"][0].update(max_age_seconds=float("nan")),
                     lambda d: d.update(schema_version=True),
                     lambda d: d.update(schema_version=2),
                     lambda d: d.update(now="2026-11-30T12:00:00")]:
            value = copy.deepcopy(self.example)
            edit(value)
            with self.assertRaises(ValueError):
                validate("evaluate", value)

    def test_schema_is_public_json_and_cannot_mutate_owner(self):
        value = schema("evaluate")
        self.assertEqual(value["$schema"], "https://json-schema.org/draft/2020-12/schema")
        json.dumps(value, allow_nan=False)
        value["properties"].clear()
        self.assertIn("sources", schema("evaluate")["properties"])

    def test_duplicate_keys_and_nonstandard_numbers_rejected(self):
        for document in ['{"schema_version": 1, "schema_version": 2}', '{"now": NaN}']:
            with self.assertRaises(ValueError):
                json.loads(document, object_pairs_hook=unique_object, parse_constant=invalid_constant)
