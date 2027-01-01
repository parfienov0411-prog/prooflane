"""Reproducible, synthetic release exercise. Writes only to a temporary directory."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

from prooflane.core import Catalog, compare_manifests, preflight


HERE = Path(__file__).with_name("ci_project")


def load(name: str):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def run() -> dict:
    first, second, stale = (load(name) for name in
                            ("release-a.json", "release-b.json", "release-stale.json"))
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        for name in ("core.txt", "renderer.txt"):
            shutil.copyfile(HERE / name, root / name)
        compiled = Catalog(load("catalog.json")).compile(load("jobs.json"), root)
        before_a = preflight(root, first, "before", load("review-a.json"))
        ordering = compare_manifests(first, second)
        stale_ordering = compare_manifests(first, stale)
        (root / "renderer.txt").write_bytes((HERE / "renderer-next.txt").read_bytes())
        after_a = preflight(root, first, "after", load("review-a.json"))
        before_b = preflight(root, second, "before", load("review-b.json"))
        stale_before = preflight(root, stale, "before", load("review-stale.json"))
        (root / "notes.txt").write_bytes((HERE / "notes-next.txt").read_bytes())
        after_b = preflight(root, second, "after", load("review-b.json"))
    result = {
        "schema_version": 1,
        "compiled": {"job_count": compiled["job_count"], "bundle_count": len(compiled["groups"]),
                     "pin_status": compiled["groups"][0]["pin_status"]},
        "ordering": ordering,
        "stale_ordering": stale_ordering,
        "preflight": {"a_before": before_a, "a_after": after_a, "b_before": before_b,
                      "b_after": after_b, "stale_before": stale_before},
    }
    good = [before_a, after_a, before_b, after_b]
    result["accepted_example"] = (
        result["compiled"] == {"job_count": 2, "bundle_count": 1, "pin_status": "MATCH"}
        and all(x["bytes_match"] and x["declared_gate_matches"] for x in good)
        and ordering["forward"]["status"] == "NO_DECLARED_CONFLICT"
        and stale_ordering["forward"]["status"] == "RECOMPOSE"
        and not stale_before["bytes_match"])
    result["note"] = "Synthetic declarations and bytes; no authenticated review or deployment."
    return result


def main() -> int:
    result = run()
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["accepted_example"] else 2


if __name__ == "__main__":
    sys.exit(main())
