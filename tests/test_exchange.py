import hashlib
import json
from pathlib import Path
import unittest
import tempfile

from scripts.validate_exchange import load_pinned_schema


ROOT = Path(__file__).parents[1]


class ExchangeTests(unittest.TestCase):
    def test_schema_substitution_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "schema.json"
            path.write_text('{"type":"object"}')
            with self.assertRaises(ValueError):
                load_pinned_schema(path)

    def test_manifest_references_and_feature_closure(self):
        manifest = json.loads((ROOT / "dependencies.json").read_text())
        self.assertIn("agent-skills-exchange-dependencies: dependencies.json", (ROOT / "SKILL.md").read_text())
        features = set(manifest["features"])
        platforms = {p["id"] for p in manifest["platforms"]}
        for category in ["platforms", "hosts", "software", "skills", "network", "credentials", "lockfiles"]:
            for item in manifest[category]:
                self.assertLessEqual(set(item["applies_to"]), features)
                if "platforms" in item:
                    self.assertLessEqual(set(item["platforms"]), platforms)
        for item in manifest["software"]:
            self.assertTrue((ROOT / item["installation"]["instructions"]).is_file())
        for item in manifest["credentials"]:
            self.assertTrue((ROOT / item["provisioning"]).is_file())
        for item in manifest["lockfiles"]:
            self.assertEqual(hashlib.sha256((ROOT / item["path"]).read_bytes()).hexdigest(), item["sha256"])

    def test_offline_feature_does_not_require_live_services(self):
        manifest = json.loads((ROOT / "dependencies.json").read_text())
        for category in ["credentials", "network"]:
            self.assertTrue(all("offline-evaluation" not in item["applies_to"] for item in manifest[category]))
        runtime = [item["id"] for item in manifest["software"]
                   if "offline-evaluation" in item["applies_to"] and item["required"]]
        self.assertEqual(runtime, ["python"])
