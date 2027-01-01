"""Run from the repository root: python -m examples.demo.

All sample files and records are generated; nothing depends on another project.
"""
import hashlib
import json
import tempfile
from pathlib import Path

from prooflane.core import Catalog, canonical_sha, compare_manifests, normalize_manifest, preflight
from prooflane.work import select_scope, work_status


def sha(b): return hashlib.sha256(b).hexdigest()


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp); (root / "engine.txt").write_bytes(b"stable engine")
    (root / "ui.txt").write_bytes(b"old UI")
    engine = sha(b"stable engine")
    catalog = Catalog({"schema_version": 1, "components": [{"id": "engine", "pins": {"engine.txt": engine}},
                        {"id": "presentation", "depends_on": ["engine"]}], "recipes": {"render": ["presentation"]}})
    plan = catalog.compile([{"id": f"unit-{n}", "recipe": "render", "params": {"n": n}} for n in range(1000)], root)
    m = {"schema_version": 1, "task_id": "ui-refresh", "author": "builder", "ids": ["unit-1"],
         "files": {"ui.txt": {"before": sha(b"old UI"), "after": sha(b"new UI")}}, "dependencies": {"engine.txt": engine}}
    gate = {"task_id": "ui-refresh", "reviewer": "reviewer", "verdict": "PASS", "manifest_sha": canonical_sha(normalize_manifest(m))}
    before = preflight(root, m, "before", gate)
    # A hypothetical overlapping change modifies the existing dependency.
    other = {"schema_version": 1, "task_id": "engine-refresh", "author": "other", "ids": [],
             "files": {"engine.txt": {"before": engine, "after": sha(b"new engine")}}}
    conflict = compare_manifests(other, m)
    work = work_status([{"at": "2027-01-01T10:00:00Z", "agent": "builder", "run_id": "run-1", "task_id": "ui-refresh", "event": "START"},
                        {"at": "2027-01-01T10:05:00Z", "agent": "builder", "run_id": "run-1", "task_id": "ui-refresh", "event": "HEARTBEAT"}],
                       "2027-01-01T10:10:00Z")
    scope = select_scope({"render": ["unit-1", "unit-2", "unit-3"]}, {"complete_groups": ["render"], "installed": ["unit-1"], "hold": ["unit-2"]})
    print(json.dumps({"jobs": plan["job_count"], "groups": len(plan["groups"]), "pins": plan["groups"][0]["pin_status"],
                      "before": before, "conflict": conflict, "work": work, "scope": scope}, indent=2))
