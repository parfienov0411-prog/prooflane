"""Synthetic shared-component impact and immutable cache exercise."""
import hashlib
import tempfile
from pathlib import Path

from prooflane.incremental import ContentCache, plan_impact


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def catalog(core_pin):
    return {"schema_version": 1, "components": [
        {"id": "core", "pins": {"core.txt": core_pin}},
        {"id": "render", "depends_on": ["core"]},
        {"id": "calculate", "depends_on": ["core"]},
        {"id": "docs", "pins": {"docs.txt": sha(b"docs")}}],
        "recipes": {"screen": ["render"], "compute": ["calculate"], "readme": ["docs"]}}


def identity(core_pin):
    return {"schema_version": 1, "source_sha": sha(b"source"), "manifest_sha": sha(b"manifest"),
            "dependency_sha": core_pin, "suite_sha": sha(b"suite"), "harness_sha": sha(b"harness"),
            "fixture_sha": sha(b"fixture"), "environment_sha": sha(b"environment"),
            "scope_ids": ["screen-1"], "input_pins": {"core.txt": core_pin}}


def run():
    old_pin, new_pin = sha(b"core-a"), sha(b"core-b")
    jobs = [{"id": "screen-1", "recipe": "screen"}, {"id": "calc-1", "recipe": "compute"},
            {"id": "docs-1", "recipe": "readme"}]
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        (root / "core.txt").write_bytes(b"core-a")
        (root / "docs.txt").write_bytes(b"docs")
        cache = ContentCache(max_bytes=1024, max_entries=2)
        stored = cache.put(identity(old_pin), {"objects": [1, 2]}, root)
        hit = cache.get(identity(old_pin), root)["status"]
        (root / "core.txt").write_bytes(b"core-b")
        impact = plan_impact(catalog(old_pin), catalog(new_pin), jobs, root=root)
        stale = cache.get(identity(old_pin), root)["status"]
    return {"affected_job_ids": impact["affected_job_ids"],
            "unchanged_job_ids": impact["unchanged_job_ids"],
            "cache_stored": stored, "cache_before_change": hit, "cache_after_change": stale,
            "note": "Synthetic planning and in-memory reuse only; no tests skipped or release approved."}


if __name__ == "__main__":
    import json
    print(json.dumps(run(), sort_keys=True, indent=2))
