import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout

from examples.evidence_reuse import run
from prooflane.__main__ import main
from prooflane.evidence import identity_sha, match_evidence, normalize_identity, plan_fixtures


def sha(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def identity(**changes):
    value = {"schema_version": 1, "source_sha": sha("source"), "manifest_sha": sha("manifest"),
             "dependency_sha": sha("dependency"), "suite_sha": sha("suite"),
             "harness_sha": sha("harness"), "fixture_sha": sha("fixture"),
             "environment_sha": sha("environment"), "scope_ids": ["a", "b"],
             "input_pins": {"source.txt": sha("source")}}
    return dict(value, **changes)


def record(ident=None, **changes):
    value = {"schema_version": 1, "id": "r1", "identity": ident or identity(), "verdict": "PASS",
             "review": {"reviewer": "other", "verdict": "PASS"}, "artifacts": {"report.txt": sha("report")}}
    return dict(value, **changes)


class EvidenceTests(unittest.TestCase):
    def test_exact_and_each_changed_dimension_stale(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "source.txt").write_bytes(b"source")
            (root / "report.txt").write_bytes(b"report")
            base = identity()
            self.assertEqual(match_evidence(base, [record()], root)["status"], "CANDIDATE_REUSE")
            for field in ("source_sha", "manifest_sha", "dependency_sha", "suite_sha", "harness_sha",
                          "fixture_sha", "environment_sha"):
                with self.subTest(field=field):
                    changed = dict(base, **{field: sha(field + " changed")})
                    self.assertEqual(match_evidence(changed, [record()], root)["status"], "STALE")
            self.assertNotEqual(identity_sha(base), identity_sha(identity(scope_ids=["a"])))

    def test_missing_ambiguous_negative_and_review(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "source.txt").write_bytes(b"source")
            (root / "report.txt").write_bytes(b"report")
            self.assertEqual(match_evidence(identity(), [], root)["status"], "MISSING")
            self.assertEqual(match_evidence(identity(), [record(), record(id="r2")], root)["status"], "AMBIGUOUS")
            self.assertEqual(match_evidence(identity(), [record(), record(id="r2", verdict="BLOCK")], root)["status"], "BLOCKED_BY_NEGATIVE")
            self.assertEqual(match_evidence(identity(), [record(review={"reviewer": "other", "verdict": "FAIL"})], root)["status"], "REVIEW_NOT_PASS")

    def test_artifact_missing_and_tampered(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "source.txt").write_bytes(b"source")
            self.assertEqual(match_evidence(identity(), [record()], root)["artifacts"]["report.txt"], "MISSING")
            (root / "report.txt").write_bytes(b"tampered")
            self.assertEqual(match_evidence(identity(), [record()], root)["artifacts"]["report.txt"], "MISMATCH")
            old = (root / "source.txt").stat()
            (root / "source.txt").write_bytes(b"change")
            os.utime(root / "source.txt", ns=(old.st_atime_ns, old.st_mtime_ns))
            self.assertEqual(match_evidence(identity(), [record()], root)["status"], "INPUT_INVALID")

    def test_invalid_identity_and_artifacts(self):
        with self.assertRaises(ValueError): normalize_identity(identity(environment_sha=None))
        with self.assertRaises(ValueError): normalize_identity(identity(scope_ids=[]))
        with self.assertRaises(ValueError): match_evidence(identity(), [record(artifacts={"../escape": sha("x")})], Path("."))

    def test_fixture_isolation_and_per_id(self):
        base = identity()
        jobs = [{"id": jid, "identity": base, "reset": {"protocol_sha": sha("reset"), "declared": True}}
                for jid in ("a", "b")]
        result = plan_fixtures(jobs)
        self.assertEqual(result["startup_count"], 1)
        self.assertEqual(result["groups"][0]["job_ids"], ["a", "b"])
        self.assertEqual(plan_fixtures([{"id": "a", "identity": base}, jobs[1]])["startup_count"], 2)
        self.assertEqual(plan_fixtures([jobs[0], {**jobs[1], "reset": {"protocol_sha": sha("different"), "declared": True}}])["startup_count"], 2)
        self.assertEqual(plan_fixtures([jobs[0], {**jobs[1], "identity": identity(environment_sha=sha("different"))}])["startup_count"], 2)
        with self.assertRaises(ValueError): plan_fixtures([jobs[0], jobs[0]])
        with self.assertRaises(ValueError): plan_fixtures([{**jobs[0], "reset": {"protocol_sha": sha("x"), "declared": False}}])

    def test_public_example(self):
        result = run()
        self.assertEqual((result["match"], result["changed_dependency"], result["negative"], result["tampered_artifact"]),
                         ("CANDIDATE_REUSE", "STALE", "BLOCKED_BY_NEGATIVE", "ARTIFACT_INVALID"))
        self.assertEqual((result["startup_count"], result["job_count"]), (1, 2))

    def test_cli_json_reports(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "source.txt").write_bytes(b"source")
            (root / "report.txt").write_bytes(b"report")
            (root / "identity.json").write_text(json.dumps(identity()), encoding="utf-8")
            (root / "records.json").write_text(json.dumps([record()]), encoding="utf-8")
            (root / "jobs.json").write_text(json.dumps([{"id": "a", "identity": identity()}]), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(["evidence", str(root / "identity.json"), str(root / "records.json"),
                                       "--root", str(root)]), 0)
            self.assertEqual(json.loads(output.getvalue())["status"], "CANDIDATE_REUSE")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(["fixtures", str(root / "jobs.json")]), 0)
            self.assertEqual(json.loads(output.getvalue())["job_count"], 1)


try:
    import jsonschema
    from referencing import Registry, Resource
except ImportError:
    jsonschema = None


@unittest.skipIf(jsonschema is None, "Install optional jsonschema to test published schemas")
class EvidenceSchemaTests(unittest.TestCase):
    def test_valid_and_invalid_documents(self):
        root = Path(__file__).resolve().parents[1] / "schemas"
        names = ("evidence-identity", "evidence-records", "fixture-jobs")
        schemas = {name: json.loads((root / f"{name}-v1.schema.json").read_text(encoding="utf-8"))
                   for name in names}
        registry = Registry()
        for schema in schemas.values():
            jsonschema.Draft202012Validator.check_schema(schema)
            registry = registry.with_resource(schema["$id"], Resource.from_contents(schema))
        samples = {"evidence-identity": identity(), "evidence-records": [record()],
                   "fixture-jobs": [{"id": "a", "identity": identity()}]}
        for name, value in samples.items():
            jsonschema.Draft202012Validator(schemas[name], registry=registry).validate(value)
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.Draft202012Validator(schemas["evidence-records"], registry=registry).validate(
                [record(identity=identity(environment_sha="bad"))])


if __name__ == "__main__":
    unittest.main()
