"""Comparable, stage-level timing evidence; never a release or speedup claim."""
from __future__ import annotations

import math
from statistics import median

from .core import digest, identifier


def normalize_benchmark(value: dict) -> dict:
    if not isinstance(value, dict) or set(value) != {"schema_version", "stage", "category", "workload_sha",
                                                "source_sha", "environment_sha", "suite_sha", "output_sha",
                                                "candidate_sha", "samples_ms"} or value["schema_version"] != 1:
        raise ValueError("Invalid benchmark record v1")
    stage = identifier(value["stage"])
    if value["category"] not in ("cold", "warm"):
        raise ValueError("Invalid benchmark category")
    result = {key: digest(value[key]) for key in ("workload_sha", "source_sha", "environment_sha",
                                                    "suite_sha", "output_sha", "candidate_sha")}
    samples = value["samples_ms"]
    if not isinstance(samples, list) or len(samples) < 3 or any(type(x) not in (int, float)
            or not math.isfinite(x) or x < 0 for x in samples):
        raise ValueError("At least three finite nonnegative samples required")
    return {"schema_version": 1, "stage": stage, "category": value["category"], **result,
            "samples_ms": [float(x) for x in samples]}


def summarize_benchmark(record: dict) -> dict:
    row = normalize_benchmark(record)
    samples = sorted(row["samples_ms"])
    return {"count": len(samples), "p50_ms": median(samples),
            "p95_ms": samples[math.ceil(0.95 * len(samples)) - 1],
            "min_ms": samples[0], "max_ms": samples[-1]}


def compare_benchmarks(before: dict, after: dict) -> dict:
    a, b = normalize_benchmark(before), normalize_benchmark(after)
    dimensions = ("stage", "category", "workload_sha", "source_sha", "environment_sha", "suite_sha", "output_sha")
    mismatches = [key for key in dimensions if a[key] != b[key]]
    if mismatches:
        return {"status": "NOT_COMPARABLE", "mismatches": mismatches,
                "note": "Only equivalent workloads, environment, suite and output can be compared."}
    return {"status": "COMPARABLE_STAGE_SAMPLES", "mismatches": [],
            "before": summarize_benchmark(a), "after": summarize_benchmark(b),
            "note": "Observed stage samples only; no whole-system speedup or release claim."}
