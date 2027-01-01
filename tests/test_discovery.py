import hashlib
import tempfile
import unittest
from pathlib import Path

from prooflane.discovery import discover, symbol_index


def sha(data): return hashlib.sha256(data).hexdigest()


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "core.py").write_bytes(b"def solve(x): return x\n")
        (self.root / "view.py").write_bytes(b"class View:\n    def draw(self): pass\n")
        self.catalog = {"schema_version": 1, "components": [
            {"id": "core", "version": "1.0", "interface": "core.solve(x)",
             "capabilities": ["solve"], "supported_inputs": ["integer"],
             "tests": ["test_core.py"], "pins": {"core.py": sha((self.root / "core.py").read_bytes())}},
            {"id": "view", "version": "1.0", "interface": "View.draw()",
             "capabilities": ["render"], "supported_inputs": ["integer"],
             "tests": ["test_view.py"], "depends_on": ["core"],
             "pins": {"view.py": sha((self.root / "view.py").read_bytes())}}], "recipes": {}}

    def test_exact_lookup_and_closure(self):
        r = discover(self.catalog, {"capability": "render", "input": "integer"}, self.root)
        self.assertEqual(r["status"], "ONE_ELIGIBLE_DECLARATION")
        self.assertEqual(r["candidates"][0]["closure"], ["core", "view"])
        self.assertEqual(len(r["candidates"][0]["pins"]), 2)

    def test_stale_dependency_and_unsupported_input(self):
        (self.root / "core.py").write_bytes(b"changed")
        self.assertEqual(discover(self.catalog, {"capability": "render"}, self.root)["candidates"][0]["status"], "STALE_PIN")
        self.assertEqual(discover(self.catalog, {"capability": "render", "input": "image"}, self.root)["candidates"][0]["status"], "UNSUPPORTED_INPUT")

    def test_ambiguity_and_incomplete(self):
        extra = dict(self.catalog["components"][0], id="other")
        self.catalog["components"].append(extra)
        self.assertEqual(discover(self.catalog, {"capability": "solve"}, self.root)["status"], "AMBIGUOUS")
        del self.catalog["components"][0]["tests"]
        self.assertEqual(discover(self.catalog, {"capability": "solve"}, self.root)["candidates"][0]["status"], "INCOMPLETE")

    def test_invalid_paths_and_missing(self):
        self.catalog["components"][0]["tests"] = ["../escape.py"]
        with self.assertRaises(ValueError): discover(self.catalog, {"capability": "solve"}, self.root)
        self.assertEqual(symbol_index(self.root, ["missing.py"])["files"][0]["status"], "MISSING")
        with self.assertRaises(ValueError): symbol_index(self.root, ["core.py", "CORE.py"])

    def test_ast_duplicate_names_and_parse_error(self):
        (self.root / "broken.py").write_bytes(b"def oops(: pass\n")
        (self.root / "duplicate.py").write_bytes(b"def same(): pass\nclass C:\n    def same(self): pass\n")
        r = symbol_index(self.root, ["duplicate.py", "broken.py"])["files"]
        self.assertEqual(r[0]["symbols"][2]["name"], "C.same")
        self.assertEqual(r[1]["status"], "PARSE_ERROR")


if __name__ == "__main__": unittest.main()
