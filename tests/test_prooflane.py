import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from prooflane.core import (Catalog, canonical_sha, compare_manifests, normalize_manifest,
                            preflight, read_pin, relative_path)
from prooflane.work import select_scope, work_status


A, B, C = [hashlib.sha256(x).hexdigest() for x in (b"a", b"b", b"c")]


def manifest(task="one", author="builder", files=None, deps=None, ids=None):
    return {"schema_version": 1, "task_id": task, "author": author,
            "files": files if files is not None else {"lib/a.py": {"before": A, "after": B}},
            "dependencies": deps if deps is not None else {}, "ids": ids or []}


def catalog():
    return {"schema_version": 1, "components": [
        {"id": "core", "pins": {"lib/a.py": A}},
        {"id": "view", "depends_on": ["core"], "pins": {"lib/b.py": B}}],
        "recipes": {"render": ["view"], "compute": ["core"]}}


class CatalogTests(unittest.TestCase):
    def test_dependency_order(self):
        self.assertEqual(Catalog(catalog()).closure(["view"]), ["core", "view"])

    def test_cycle(self):
        c = catalog(); c["components"][0]["depends_on"] = ["view"]
        with self.assertRaises(ValueError): Catalog(c)

    def test_unknown_dependency(self):
        c = catalog(); c["components"][1]["depends_on"] = ["missing"]
        with self.assertRaises(ValueError): Catalog(c)

    def test_duplicate_component(self):
        c = catalog(); c["components"].append(c["components"][0])
        with self.assertRaises(ValueError): Catalog(c)

    def test_batch_1000_distinct_jobs(self):
        jobs = [{"id": f"j{i}", "recipe": "render", "parameters": {"n": i}} for i in range(1000)]
        result = Catalog(catalog()).compile(jobs)
        self.assertEqual(result["job_count"], 1000)
        self.assertEqual(len(result["groups"]), 1)
        self.assertEqual(len({j["job_sha"] for j in result["groups"][0]["jobs"]}), 1000)
        self.assertIsNone(result["groups"][0]["candidate_key"])

    def test_verified_bundle_reads_unique_pins_twice(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / "lib").mkdir()
            (root / "lib/a.py").write_bytes(b"a"); (root / "lib/b.py").write_bytes(b"b")
            jobs = [{"id": f"j{i}", "recipe": "render"} for i in range(10)]
            with patch("prooflane.core.read_pin", wraps=read_pin) as read:
                result = Catalog(catalog()).compile(jobs, root)
            self.assertEqual(read.call_count, 4)
            self.assertEqual(result["groups"][0]["pin_status"], "MATCH")
            (root / "lib/b.py").write_bytes(b"changed")
            bad = Catalog(catalog()).compile(jobs, root)["groups"][0]
            self.assertEqual(bad["pin_status"], "MISMATCH")
            self.assertIsNone(bad["candidate_key"])

    def test_midpass_drift(self):
        jobs = [{"id": "j1", "recipe": "compute"}]
        with patch("prooflane.core.read_pin", side_effect=[A, C]):
            self.assertIsNone(Catalog(catalog()).compile(jobs, Path("."))["groups"][0]["candidate_key"])

    def test_conflicting_declared_pins(self):
        c = catalog(); c["components"][1]["pins"]["lib/a.py"] = B
        with self.assertRaises(ValueError): Catalog(c).compile([{"id": "j", "recipe": "render"}])


class ReleaseTests(unittest.TestCase):
    def test_directional_compatibility(self):
        a = manifest(); b = manifest("two", files={"lib/a.py": {"before": B, "after": C}})
        r = compare_manifests(a, b)
        self.assertEqual(r["forward"]["status"], "NO_DECLARED_CONFLICT")
        self.assertEqual(r["reverse"]["status"], "RECOMPOSE")

    def test_dependency_drift(self):
        b = manifest("two", files={"main.py": {"before": A, "after": C}}, deps={"lib/a.py": A})
        self.assertEqual(compare_manifests(manifest(), b)["forward"]["blockers"][0]["reason"], "NEXT_DEPENDENCY_CHANGED")

    def test_path_hierarchy_conflict(self):
        a = manifest(files={"lib": {"before": None, "after": B}})
        self.assertEqual(compare_manifests(a, manifest("two"))["forward"]["blockers"][0]["reason"], "PATH_HIERARCHY_COLLISION")

    def test_scope_overlap(self):
        self.assertEqual(compare_manifests(manifest(ids=["x"]), manifest("two", ids=["x", "y"]))["shared_ids"], ["x"])

    def test_path_validation(self):
        for path in ("../x", "a/../x", "/etc/passwd", "C:/x", "a\\x", "a//b", "x:stream", "aux.txt", "a./x", ".git/config", "a b"):
            with self.subTest(path=path), self.assertRaises(ValueError): relative_path(path)

    def test_path_case_collision(self):
        with self.assertRaises(ValueError): normalize_manifest(manifest(files={"A.py": {"before": A, "after": B}, "a.py": {"before": A, "after": C}}))

    def test_gate_and_readback(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "lib/a.py"; p.parent.mkdir(); p.write_bytes(b"a")
            m = manifest(); sha = canonical_sha(normalize_manifest(m))
            gate = {"task_id": "one", "reviewer": "reviewer", "manifest_sha": sha, "verdict": "PASS"}
            r = preflight(Path(d), m, "before", gate)
            self.assertTrue(r["bytes_match"] and r["declared_gate_matches"])
            self.assertFalse(preflight(Path(d), m, "after", gate)["bytes_match"])
            p.write_bytes(b"b")
            self.assertTrue(preflight(Path(d), m, "after", gate)["bytes_match"])
            self.assertFalse(preflight(Path(d), m, "after", dict(gate, reviewer="BUILDER"))["declared_gate_matches"])
            self.assertFalse(preflight(Path(d), m, "after", dict(gate, manifest_sha=C))["declared_gate_matches"])

    def test_absence_vs_existing_and_missing_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            m = manifest(files={"new.txt": {"before": None, "after": A}}, deps={"missing.txt": B})
            r = preflight(Path(d), m, "before")
            self.assertEqual(r["checks"], {"new.txt": "MATCH", "missing.txt": "MISMATCH"})

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / "a").write_bytes(b"a")
            try: (root / "link").symlink_to(root / "a")
            except OSError: self.skipTest("Symlinks not available on this host")
            with self.assertRaises(ValueError): read_pin(root, "link")

    def test_canonical_identity(self):
        self.assertEqual(canonical_sha({"b": 2, "a": 1}), canonical_sha({"a": 1, "b": 2}))


def event(kind, minute, agent="builder", run="r1", task="t1", **kw):
    return dict(at=f"2027-01-01T10:{minute:02d}:00Z", agent=agent, run_id=run, task_id=task, event=kind, **kw)


class WorkTests(unittest.TestCase):
    def view(self, *events): return work_status(list(events), "2027-01-01T10:40:00Z")

    def test_missing_signal_unknown(self):
        self.assertEqual(self.view(event("START", 1))["agents"][0]["status"], "UNKNOWN_NO_SIGNAL")

    def test_heartbeat(self):
        self.assertEqual(self.view(event("START", 1), event("HEARTBEAT", 31))["agents"][0]["status"], "REPORTED_ACTIVE")

    def test_end_immutable(self):
        r = self.view(event("START", 1), event("END", 20, outcome="DONE"), event("HEARTBEAT", 39))["agents"][0]
        self.assertEqual(r["status"], "DONE"); self.assertEqual(r["elapsed_wall_seconds"], 19*60)

    def test_orphan_and_wrong_task(self):
        r = self.view(event("HEARTBEAT", 2), event("START", 3), event("END", 4, task="other", outcome="DONE"))
        self.assertEqual(r["rejected_event_indexes"], [0, 2])

    def test_unclosed_previous_run(self):
        self.assertEqual(self.view(event("START", 1), event("START", 34, run="r2"))["agents"][0]["previous_open"], 1)

    def test_future_rejected(self):
        self.assertEqual(self.view(event("START", 41))["rejected_event_indexes"], [0])

    def test_duplicate_start_does_not_refresh(self):
        self.assertEqual(self.view(event("START", 1), event("START", 39))["agents"][0]["status"], "UNKNOWN_NO_SIGNAL")


class ScopeTests(unittest.TestCase):
    def test_unknown_inventory_not_eligible(self):
        r = select_scope({"one": ["a", "b"], "two": ["c", "d"]}, {"complete_groups": ["one"], "installed": ["a"], "hold": ["c"]})
        self.assertEqual(r["eligible_count"], 1)
        self.assertEqual(r["groups"][1]["unknown"], ["d"])

    def test_duplicate_scope_membership(self):
        with self.assertRaises(ValueError): select_scope({"one": ["a"], "two": ["a"]}, {})

    def test_contradictory_inventory(self):
        with self.assertRaises(ValueError): select_scope({"one": ["a"]}, {"installed": ["a"], "active": ["a"]})


if __name__ == "__main__":
    unittest.main()
