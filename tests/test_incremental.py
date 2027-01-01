import concurrent.futures
import io
import json
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout

from examples.incremental import catalog, identity, run, sha
from prooflane.evidence import identity_sha
from prooflane.__main__ import main
from prooflane.incremental import ContentCache, plan_impact


class ImpactTests(unittest.TestCase):
    def jobs(self):
        return [{"id": "screen-1", "recipe": "screen"}, {"id": "calc-1", "recipe": "compute"},
                {"id": "docs-1", "recipe": "readme"}]

    def test_shared_change_and_unrelated_component(self):
        old, new = catalog(sha(b"a")), catalog(sha(b"b"))
        result = plan_impact(old, new, self.jobs())
        self.assertEqual(result["changed_components"], ["core"])
        self.assertEqual(result["affected_components"], ["calculate", "core", "render"])
        self.assertEqual(result["affected_job_ids"], ["calc-1", "screen-1"])
        self.assertEqual(result["unchanged_job_ids"], ["docs-1"])

    def test_changed_path_unknown_path_and_recipe_change(self):
        model = catalog(sha(b"a"))
        self.assertEqual(plan_impact(model, model, self.jobs(), ["docs.txt"])["affected_job_ids"], ["docs-1"])
        self.assertEqual(len(plan_impact(model, model, self.jobs(), ["unknown.txt"])["affected_job_ids"]), 3)
        changed = catalog(sha(b"a"))
        changed["recipes"]["readme"] = ["docs", "core"]
        self.assertEqual(plan_impact(model, changed, self.jobs())["affected_job_ids"], ["docs-1"])

    def test_live_pin_drift_and_invalid_graph(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "core.txt").write_bytes(b"a")
            (root / "docs.txt").write_bytes(b"docs")
            model = catalog(sha(b"a"))
            self.assertEqual(plan_impact(model, model, self.jobs(), root=root)["affected_job_ids"], [])
            (root / "core.txt").write_bytes(b"b")
            self.assertEqual(plan_impact(model, model, self.jobs(), root=root)["affected_job_ids"], ["calc-1", "screen-1"])
        cycle = catalog(sha(b"a"))
        cycle["components"][0]["depends_on"] = ["render"]
        with self.assertRaises(ValueError): plan_impact(cycle, cycle, self.jobs())

    def test_cli_impact_report(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = [root / name for name in ("before.json", "after.json", "jobs.json")]
            for path, value in zip(paths, (catalog(sha(b"a")), catalog(sha(b"b")), self.jobs())):
                path.write_text(json.dumps(value), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(["impact", *(str(path) for path in paths)]), 0)
            self.assertEqual(json.loads(output.getvalue())["unchanged_job_ids"], ["docs-1"])


class CacheTests(unittest.TestCase):
    def test_immutable_result_and_same_metadata_edit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "core.txt"
            path.write_bytes(b"a")
            key = identity(sha(b"a"))
            cache = ContentCache(max_bytes=1000, max_entries=2)
            self.assertEqual(cache.put(key, {"values": [1]}, root), "STORED")
            found = cache.get(key, root)
            self.assertEqual(found["status"], "HIT")
            found["value"]["values"].append(2)
            self.assertEqual(cache.get(key, root)["value"], {"values": [1]})
            prior = path.stat()
            path.write_bytes(b"b")
            os.utime(path, ns=(prior.st_atime_ns, prior.st_mtime_ns))
            self.assertEqual(cache.get(key, root)["status"], "INPUT_INVALID")

    def test_eviction_tamper_limits_and_concurrency(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "core.txt").write_bytes(b"a")
            cache = ContentCache(max_bytes=70, max_entries=2)
            keys = [dict(identity(sha(b"a")), environment_sha=sha(str(i).encode())) for i in range(3)]
            for i, key in enumerate(keys): self.assertEqual(cache.put(key, {"n": i}, root), "STORED")
            self.assertEqual(cache.stats()["entries"], 2)
            self.assertEqual(cache.get(keys[0], root)["status"], "MISS")
            self.assertEqual(cache.put(keys[2], {"data": "x" * 100}, root), "TOO_LARGE")
            target = identity_sha(keys[2])
            raw, checksum, length = cache._entries[target]
            cache._entries[target] = (b"tampered", checksum, length)
            self.assertEqual(cache.get(keys[2], root)["status"], "INVALID_ENTRY")
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(lambda _: (cache.put(keys[1], {"n": 1}, root),
                                                    cache.get(keys[1], root)["status"]), range(12)))
            self.assertTrue(all(result[0] == "STORED" and result[1] == "HIT" for result in results))
            self.assertLessEqual(cache.stats()["bytes"], 70)
            with self.assertRaises(ValueError): ContentCache(max_bytes=0)

    def test_public_example(self):
        result = run()
        self.assertEqual(result["affected_job_ids"], ["calc-1", "screen-1"])
        self.assertEqual(result["unchanged_job_ids"], ["docs-1"])
        self.assertEqual(result["cache_after_change"], "INPUT_INVALID")


if __name__ == "__main__":
    unittest.main()
