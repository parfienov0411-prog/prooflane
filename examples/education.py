"""Standalone synthetic education workflow, built only with public sample data.

Run: python -m examples.education
No student records, private bank, lesson renderer or production deployment.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from prooflane.core import Catalog, canonical_sha, compare_manifests, normalize_manifest, preflight, read_pin
from prooflane.work import select_scope


FAMILIES = ("fraction", "proportion", "linear-equation")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=True) + "\n").encode()


def jobs_for(n: int) -> list[dict]:
    jobs = []
    for i in range(1, n + 1):
        params = {
            "fraction": {"a": i, "b": i + 1, "c": i + 2, "d": i + 3},
            "proportion": {"a": i + 1, "b": i + 2, "c": i + 3},
            "linear-equation": {"a": i + 1, "b": i - 2, "c": (i + 1) * (i - 3) + i - 2},
        }
        for family in FAMILIES:
            jobs.append({"id": f"{family}-{i}", "recipe": family, "params": params[family]})
    return jobs


def check_math(job: dict) -> bool:
    p = job["params"]
    a, b, c = (p[k] for k in ("a", "b", "c"))
    if job["recipe"] == "fraction":
        d = p["d"]
        answer = Fraction(a, b) + Fraction(c, d)
        return answer * b * d == a * d + c * b
    if job["recipe"] == "proportion":
        answer = Fraction(a * c, b)
        return answer * b == a * c
    if job["recipe"] == "linear-equation":
        answer = Fraction(c - b, a)
        return answer * a + b == c
    return False


def run(n: int = 400) -> dict:
    if type(n) is not int or n < 3 or n > 10_000:
        raise ValueError("n must be an integer from 3 to 10000")
    jobs = jobs_for(n)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        payloads = {
            "contract.json": json_bytes({"version": 1, "arithmetic": "exact rational", "locale_neutral": True}),
            "presentation.json": json_bytes({"theme": "light", "hint": "on-demand"}),
            "fraction.json": json_bytes({"operation": "add fractions"}),
            "proportion.json": json_bytes({"operation": "solve proportional relation"}),
            "linear-equation.json": json_bytes({"operation": "solve ax+b=c"}),
        }
        for name, payload in payloads.items():
            (root / name).write_bytes(payload)
        hashes = {name: sha(payload) for name, payload in payloads.items()}
        catalog = Catalog({
            "schema_version": 1,
            "components": [
                {"id": "contract", "pins": {"contract.json": hashes["contract.json"]}},
                {"id": "presentation", "pins": {"presentation.json": hashes["presentation.json"]}},
                *[{"id": family, "depends_on": ["contract", "presentation"],
                   "pins": {f"{family}.json": hashes[f"{family}.json"]}} for family in FAMILIES],
            ],
            "recipes": {family: [family] for family in FAMILIES},
        })
        # Count actual read_pin calls on the existing implementation.
        with patch("prooflane.core.read_pin", wraps=read_pin) as observed:
            plan = catalog.compile(jobs, root)
            reads = observed.call_count

        ids_by_family = {f: [j["id"] for j in jobs if j["recipe"] == f] for f in FAMILIES}
        scopes = select_scope(ids_by_family, {
            "complete_groups": list(FAMILIES),
            "installed": [ids_by_family["fraction"][0]],
            "active": [ids_by_family["proportion"][0]],
            "hold": [ids_by_family["linear-equation"][0]],
        })
        next_presentation = json_bytes({"theme": "high-contrast", "hint": "on-demand"})
        release = {
            "schema_version": 1, "task_id": "shared-presentation", "author": "sample-builder",
            "ids": [j["id"] for j in jobs],
            "files": {"presentation.json": {"before": hashes["presentation.json"], "after": sha(next_presentation)}},
            "dependencies": {"contract.json": hashes["contract.json"]},
        }
        gate = {"task_id": release["task_id"], "reviewer": "sample-reviewer", "verdict": "PASS",
                "manifest_sha": canonical_sha(normalize_manifest(release))}
        # The gate is synthetic; it illustrates binding, not independent review.
        before = preflight(root, release, "before", gate)
        competing = {"schema_version": 1, "task_id": "change-contract", "author": "sample-maintainer", "ids": [],
                     "files": {"contract.json": {"before": hashes["contract.json"], "after": sha(b"new contract")}}}
        conflict = compare_manifests(competing, release)

        # Only this temporary synthetic file is changed; Prooflane itself never deploys.
        (root / "presentation.json").write_bytes(next_presentation)
        after = preflight(root, release, "after", gate)
        (root / "contract.json").write_bytes(b"new contract")
        drift = preflight(root, release, "after", gate)
        return {
            "synthetic_jobs": len(jobs),
            "families": {f: len(ids_by_family[f]) for f in FAMILIES},
            "exact_math_checks_passed": sum(check_math(j) for j in jobs),
            "component_bundles": len(plan["groups"]),
            "all_bundle_pins_match": all(g["pin_status"] == "MATCH" for g in plan["groups"]),
            "distinct_contract_files": plan["distinct_files"],
            "observed_pin_reads": reads,
            "eligible_unclaimed_jobs": scopes["eligible_count"],
            "shared_presentation_target_ids": len(release["ids"]),
            "new_task_ids_created_by_presentation_change": 0,
            "preflight_before_match": before["bytes_match"],
            "preflight_after_match": after["bytes_match"],
            "contract_change_first": conflict["forward"]["status"],
            "presentation_change_first": conflict["reverse"]["status"],
            "modified_dependency_detected": not drift["bytes_match"],
            "review_gate": "SIMULATED (not independent or authenticated)",
            "scope": "Generated examples only; no production adoption or performance claim",
        }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
