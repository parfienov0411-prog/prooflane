import unittest

from examples.education import check_math, jobs_for, run


class EducationExampleTests(unittest.TestCase):
    def test_exact_math_and_identity(self):
        jobs = jobs_for(20)
        self.assertEqual(len({j["id"] for j in jobs}), 60)
        self.assertTrue(all(check_math(j) for j in jobs))

    def test_batch_and_release(self):
        result = run(10)
        self.assertEqual(result["synthetic_jobs"], 30)
        self.assertEqual(result["component_bundles"], 3)
        self.assertEqual(result["distinct_contract_files"], 5)
        self.assertEqual(result["observed_pin_reads"], 10)
        self.assertEqual(result["eligible_unclaimed_jobs"], 27)
        self.assertEqual(result["shared_presentation_target_ids"], 30)
        self.assertEqual(result["new_task_ids_created_by_presentation_change"], 0)
        self.assertTrue(result["preflight_before_match"])
        self.assertTrue(result["preflight_after_match"])
        self.assertTrue(result["all_bundle_pins_match"])
        self.assertEqual(result["contract_change_first"], "RECOMPOSE")
        self.assertEqual(result["presentation_change_first"], "NO_DECLARED_CONFLICT")
        self.assertTrue(result["modified_dependency_detected"])

    def test_invalid_size(self):
        for size in (0, 2, 10001, True):
            with self.assertRaises(ValueError):
                run(size)
