import math
import unittest

from prooflane.benchmark import compare_benchmarks, normalize_benchmark, summarize_benchmark


def record(**changes):
    row = {"schema_version": 1, "stage": "planning", "category": "warm",
           "workload_sha": "a" * 64, "source_sha": "b" * 64,
           "environment_sha": "c" * 64, "suite_sha": "d" * 64,
           "output_sha": "e" * 64, "candidate_sha": "f" * 64,
           "samples_ms": [1, 2, 3, 4, 5]}
    return row | changes


class BenchmarkTests(unittest.TestCase):
    def test_summary_and_comparable(self):
        self.assertEqual(summarize_benchmark(record())["p50_ms"], 3)
        self.assertEqual(summarize_benchmark(record())["p95_ms"], 5)
        self.assertEqual(compare_benchmarks(record(), record(candidate_sha="0" * 64))["status"],
                         "COMPARABLE_STAGE_SAMPLES")

    def test_mismatch_rejected(self):
        for field in ("stage", "category", "workload_sha", "source_sha", "environment_sha", "suite_sha", "output_sha"):
            value = "cold" if field == "category" else "other" if field == "stage" else "0" * 64
            with self.subTest(field=field):
                result = compare_benchmarks(record(), record(**{field: value}))
                self.assertEqual(result["status"], "NOT_COMPARABLE")
                self.assertIn(field, result["mismatches"])

    def test_invalid_samples(self):
        for samples in ([], [1, 2], [1, 2, math.nan], [1, 2, math.inf], [1, 2, -1], [1, 2, True]):
            with self.subTest(samples=samples), self.assertRaises(ValueError):
                normalize_benchmark(record(samples_ms=samples))


if __name__ == "__main__": unittest.main()
