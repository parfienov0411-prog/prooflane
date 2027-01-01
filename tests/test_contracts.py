import unittest

from prooflane.contracts import generate_boundaries, plan_boundary_fixtures


def contract(kind="integer", **spec):
    return {"schema_version": 1, "id": "sample", "fields": {"x": {"type": kind, **spec}}}


class ContractTests(unittest.TestCase):
    def test_integer_exclusive_fractional_and_exclusion(self):
        r = generate_boundaries(contract(min="1/2", max="4", max_inclusive=False, exclude=["2"]))
        by_value = {x["value"]: x["expected"] for x in r["cases"]}
        self.assertEqual(by_value["1/2"], "INVALID")
        self.assertEqual(by_value["1"], "VALID")
        self.assertEqual(by_value["2"], "INVALID")
        self.assertEqual(by_value["4"], "INVALID")
        self.assertEqual(by_value["1/0"], "INVALID")

    def test_empty_domains(self):
        self.assertEqual(generate_boundaries(contract(min="1", max="1", exclude=["1"]))["empty_fields"], ["x"])
        self.assertEqual(generate_boundaries(contract(min="1/2", max="3/4"))["empty_fields"], ["x"])
        self.assertEqual(generate_boundaries(contract("rational", min="1", max="1", min_inclusive=False))["empty_fields"], ["x"])

    def test_rational_open_interval_still_has_valid(self):
        r = generate_boundaries(contract("rational", min="0", max="1", min_inclusive=False, max_inclusive=False,
                                         exclude=["1/2", "1/4", "3/4"]))
        self.assertNotIn("x", r["empty_fields"])
        self.assertTrue(any(x["expected"] == "VALID" for x in r["cases"]))

    def test_determinism_and_fingerprints(self):
        a = generate_boundaries(contract("rational", min="0/2", max="2/2"))
        b = generate_boundaries(contract("rational", min="0", max="1"))
        self.assertEqual(a, b)
        self.assertEqual(len({x["id"] for x in a["cases"]}), len(a["cases"]))
        self.assertTrue(all(len(x["input_sha"]) == 64 for x in a["cases"]))
        self.assertEqual(generate_boundaries(contract(exclude=["2", "1"])),
                         generate_boundaries(contract(exclude=["1", "2"])))

    def test_invalid_declarations(self):
        for spec in ({"min": "1/0"}, {"min": "2", "max": "1"},
                     {"exclude": ["1/2"]}, {"min_inclusive": False},
                     {"min": "abc"}, {"unit": "bad unit"}):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                generate_boundaries(contract(**spec))

    def test_exact_fixture_plan_keeps_case_ids(self):
        generated = generate_boundaries(contract(min="0", max="1"))
        sha = "a" * 64
        identity = {"schema_version": 1, "source_sha": sha, "manifest_sha": sha,
                    "dependency_sha": sha, "suite_sha": sha, "harness_sha": sha,
                    "fixture_sha": sha, "environment_sha": sha,
                    "scope_ids": ["template"], "input_pins": {"contract.json": sha}}
        result = plan_boundary_fixtures(generated, identity)
        self.assertEqual(result["plan"]["job_count"], len(generated["cases"]))
        self.assertEqual(result["plan"]["startup_count"], len(generated["cases"]))
        self.assertEqual(len({j["identity"]["fixture_sha"] for j in result["jobs"]}), len(generated["cases"]))


if __name__ == "__main__": unittest.main()
