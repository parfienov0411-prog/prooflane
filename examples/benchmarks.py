"""Synthetic, actual repeated stage timings. Output is a raw JSON CI artifact."""
import hashlib
import json
import platform
import tempfile
import time
from pathlib import Path

from prooflane.benchmark import compare_benchmarks
from prooflane.core import Catalog, canonical_sha
from prooflane.evidence import plan_fixtures
from prooflane.incremental import ContentCache


def sha(data): return hashlib.sha256(data).hexdigest()


def samples(stage, category, workload, source, environment, suite, candidate, func):
    raw, output = [], None
    for _ in range(7):
        started = time.perf_counter_ns()
        result = func()
        raw.append((time.perf_counter_ns() - started) / 1e6)
        fingerprint = canonical_sha(result)
        if output is not None and fingerprint != output:
            raise RuntimeError("Non-equivalent repeated output")
        output = fingerprint
    return {"schema_version": 1, "stage": stage, "category": category,
            "workload_sha": workload, "source_sha": source, "environment_sha": environment,
            "suite_sha": suite, "output_sha": output, "candidate_sha": candidate,
            "samples_ms": raw}


def main():
    environment = canonical_sha({"python": platform.python_version(),
                                 "implementation": platform.python_implementation(),
                                 "platform": platform.platform(), "machine": platform.machine(),
                                 "processor": platform.processor()})
    checkout = Path(__file__).resolve().parents[1]
    candidate = canonical_sha({path: sha((checkout / path).read_bytes()) for path in
                            ("prooflane/core.py", "prooflane/evidence.py", "prooflane/incremental.py",
                             "prooflane/benchmark.py", "examples/benchmarks.py")})
    source = sha(b"public synthetic core")
    suite = sha(b"prooflane-public-benchmark-v1")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "core.txt").write_bytes(b"public synthetic core")
        pin = sha((root / "core.txt").read_bytes())
        catalog = {"schema_version": 1, "components": [{"id": "core", "pins": {"core.txt": pin}}],
                   "recipes": {"one": ["core"]}}
        jobs = [{"id": f"job-{n}", "recipe": "one", "params": {"n": n}} for n in range(100)]
        identity = {"schema_version": 1, **{k: sha(k.encode()) for k in
                    ("source_sha", "manifest_sha", "dependency_sha", "suite_sha", "harness_sha",
                     "fixture_sha", "environment_sha")},
                    "scope_ids": [f"job-{n}" for n in range(100)], "input_pins": {"core.txt": pin}}
        fixture_jobs = [{"id": row["id"], "identity": identity,
                         "reset": {"protocol_sha": sha(b"synthetic reset"), "declared": True}} for row in jobs]
        cache = ContentCache()
        if cache.put(identity, {"result": list(range(100))}, root) != "STORED":
            raise RuntimeError("Cache setup failed")
        stages = [
            ("component_planning", "warm", canonical_sha({"catalog": catalog, "jobs": jobs}),
             lambda: Catalog(catalog).compile(jobs, root)),
            ("cache_lookup", "warm", canonical_sha(identity), lambda: cache.get(identity, root)),
            ("fixture_planning", "warm", canonical_sha(fixture_jobs), lambda: plan_fixtures(fixture_jobs)),
        ]
        records = []
        for stage, category, workload, func in stages:
            first = samples(stage, category, workload, source, environment, suite, candidate, func)
            second = samples(stage, category, workload, source, environment, suite, candidate, func)
            records.append({"first": first, "second": second, "comparison": compare_benchmarks(first, second)})
    print(json.dumps({"records": records, "note": "Public synthetic stage samples; no whole-system claim."}, indent=2))


if __name__ == "__main__": main()
