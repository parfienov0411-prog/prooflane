import hashlib
import os
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from prooflane.storage import audit_files, compare_sqlite_snapshots


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_duplicates_unique_and_protected(self):
        for name, body in (("a.txt", b"same"), ("b.txt", b"same"), ("c.txt", b"unique")):
            (self.root / name).write_bytes(body)
        r = audit_files(self.root, ["a.txt", "b.txt", "c.txt", "missing.txt"], protected=["b.txt"])
        self.assertEqual(len(r["duplicates"]), 1)
        self.assertEqual(r["duplicates"][0]["named_survivor"], "b.txt")
        self.assertEqual(r["duplicates"][0]["status"], "PROTECTED_OR_ACTIVE")
        self.assertEqual(next(x for x in r["files"] if x["path"] == "c.txt")["data_status"], "UNIQUE_BYTES")
        self.assertEqual(r["logical_bytes"], 14)
        self.assertEqual(next(x for x in r["files"] if x["path"] == "missing.txt")["status"], "MISSING_OR_UNREADABLE")

    def test_hardlink_not_duplicate_copy(self):
        (self.root / "a.txt").write_bytes(b"same")
        try: os.link(self.root / "a.txt", self.root / "link.txt")
        except OSError: self.skipTest("Hardlinks unavailable")
        r = audit_files(self.root, ["a.txt", "link.txt"])
        self.assertEqual(r["duplicates"], [])
        self.assertEqual(sum(x["hardlink_alias"] for x in r["files"]), 1)

    def test_invalid_scope(self):
        with self.assertRaises(ValueError): audit_files(self.root, ["../escape"])
        with self.assertRaises(ValueError): audit_files(self.root, ["a.txt", "A.txt"])
        with self.assertRaises(ValueError): audit_files(self.root, ["a.txt"], protected=["outside.txt"])

    def _pair(self):
        a, b = self.root / "old.db", self.root / "new.db"
        with closing(sqlite3.connect(a)) as db:
            db.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, label TEXT)")
            db.executemany("INSERT INTO items VALUES (?, ?)", [(1, "one"), (2, "two")])
            db.commit()
        shutil.copyfile(a, b)
        return a, b

    def test_closed_sqlite_preservation_and_unique_rows(self):
        a, b = self._pair()
        with closing(sqlite3.connect(b)) as db:
            db.execute("INSERT INTO items VALUES (3, 'three')")
            db.commit()
        r = compare_sqlite_snapshots(self.root, a.name, b.name, sha(a), sha(b))
        self.assertEqual(r["status"], "PRESERVED_ROWS_CANDIDATE")
        self.assertEqual(r["baseline_rows"], {"items": 2})
        self.assertEqual(r["candidate_rows"], {"items": 3})
        with closing(sqlite3.connect(b)) as db:
            db.execute("DELETE FROM items WHERE id=2")
            db.commit()
        r = compare_sqlite_snapshots(self.root, a.name, b.name, sha(a), sha(b))
        self.assertEqual(r["status"], "ROWS_MISSING")
        self.assertEqual(r["missing_rows"], {"items": 1})

    def test_stale_pin_and_sidecar_rejected(self):
        a, b = self._pair()
        expected = sha(a)
        a.write_bytes(a.read_bytes() + b"changed")
        self.assertEqual(compare_sqlite_snapshots(self.root, a.name, b.name, expected, sha(b))["status"], "STALE_PIN")
        a.write_bytes(a.read_bytes()[:-7])
        (self.root / "new.db-wal").write_bytes(b"active")
        self.assertEqual(compare_sqlite_snapshots(self.root, a.name, b.name, sha(a), sha(b))["status"], "REJECTED_SIDECAR")


if __name__ == "__main__": unittest.main()
