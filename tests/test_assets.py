import tempfile
import unittest
import hashlib
from pathlib import Path

from prooflane.assets import map_assets


class AssetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "index.html").write_text('<link rel="stylesheet" href="style.css"><script src="app.js"></script>'
                                               '<script src="app.js"></script><img src="missing.png">', encoding="utf-8")
        (self.root / "style.css").write_text("body{background:url(icon.svg)}", encoding="utf-8")
        (self.root / "app.js").write_text("import './module.js';", encoding="utf-8")
        (self.root / "icon.svg").write_text("<svg/>", encoding="utf-8")
        (self.root / "module.js").write_text("export const x=1;", encoding="utf-8")

    def test_map_missing_duplicates_order_and_hints(self):
        r = map_assets(self.root, ["index.html"])
        self.assertEqual(r["files"]["missing.png"]["status"], "MISSING")
        self.assertEqual(r["duplicate_references"], {"app.js": 2})
        self.assertEqual(r["script_order"]["index.html"], ["app.js", "app.js"])
        self.assertEqual(next(x for x in r["references"] if x["kind"] == "js-import")["confidence"], "UNVERIFIED_LEXICAL_HINT")
        self.assertEqual(r["files"]["icon.svg"]["status"], "PINNED")

    def test_version_and_unsafe_paths(self):
        self.root.joinpath("index.html").write_text('<script src="../private.js"></script><script src="https://example.test/a.js"></script>', encoding="utf-8")
        r = map_assets(self.root, ["index.html"])
        self.assertEqual([x["status"] for x in r["references"]], ["UNSAFE_OR_UNSUPPORTED_PATH", "EXTERNAL_OR_DATA"])
        with self.assertRaises(ValueError): map_assets(self.root, ["../escape.html"])

    def test_byte_derived_version(self):
        version = hashlib.sha256((self.root / "app.js").read_bytes()).hexdigest()[:12]
        (self.root / "index.html").write_text(f'<script src="app.js?v={version}"></script>', encoding="utf-8")
        r = map_assets(self.root, ["index.html"])
        self.assertEqual(r["references"][0]["version_status"], "BYTE_PREFIX_MATCH")
        (self.root / "app.js").write_text("changed", encoding="utf-8")
        self.assertEqual(map_assets(self.root, ["index.html"])["references"][0]["version_status"], "UNVERIFIED_LABEL")


if __name__ == "__main__": unittest.main()
