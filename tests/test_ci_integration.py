import json
import unittest
from pathlib import Path

from examples.ci_integration import HERE, load, run
from prooflane.core import Catalog, canonical_sha, normalize_manifest, preflight


ROOT = Path(__file__).resolve().parents[1]


class IntegrationTests(unittest.TestCase):
    def test_synthetic_release_and_stale_dependency(self):
        result = run()
        self.assertTrue(result["accepted_example"])
        self.assertEqual(result["stale_ordering"]["forward"]["blockers"],
                         [{"path": "renderer.txt", "reason": "NEXT_DEPENDENCY_CHANGED"}])
        self.assertEqual(result["preflight"]["stale_before"]["checks"]["renderer.txt"], "MISMATCH")

    def test_review_declaration_exact_manifest(self):
        manifest = load("release-a.json")
        gate = load("review-a.json")
        self.assertEqual(gate["manifest_sha"], canonical_sha(normalize_manifest(manifest)))
        bad = dict(gate, manifest_sha="0" * 64)
        self.assertFalse(preflight(HERE, manifest, "before", bad)["declared_gate_matches"])

    def test_fixture_hashes(self):
        result = Catalog(load("catalog.json")).compile(load("jobs.json"), HERE)
        self.assertEqual(result["groups"][0]["pin_status"], "MATCH")


try:
    import jsonschema
except ImportError:
    jsonschema = None


@unittest.skipIf(jsonschema is None, "Install optional jsonschema to test published schemas")
class SchemaTests(unittest.TestCase):
    def schema(self, name):
        return json.loads((ROOT / "schemas" / f"{name}-v1.schema.json").read_text(encoding="utf-8"))

    def test_valid_fixtures(self):
        for kind, name in (("catalog", "catalog.json"), ("jobs", "jobs.json"),
                           ("manifest", "release-a.json"), ("manifest", "release-b.json")):
            with self.subTest(name=name):
                schema = self.schema(kind)
                jsonschema.Draft202012Validator.check_schema(schema)
                jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).validate(load(name))
        events = [{"agent": "a", "run_id": "r", "task_id": "t", "event": "END",
                   "outcome": "DONE", "at": "2027-01-01T10:00:00Z"}]
        jsonschema.validate(events, self.schema("work-events"), format_checker=jsonschema.FormatChecker())

    def test_invalid_fixtures(self):
        cases = [
            ("catalog", dict(load("catalog.json"), schema_version=2)),
            ("jobs", [{"id": "bad id", "recipe": "render"}]),
            ("manifest", dict(load("release-a.json"), files={})),
            ("work-events", [{"agent": "a", "run_id": "r", "task_id": "t", "event": "END", "at": "2027-01-01T10:00:00Z"}]),
        ]
        for kind, value in cases:
            with self.subTest(kind=kind), self.assertRaises(jsonschema.ValidationError):
                jsonschema.validate(value, self.schema(kind), format_checker=jsonschema.FormatChecker())


if __name__ == "__main__":
    unittest.main()
