"""Synthetic, temporary, read-only Prooflane storage audit."""
import hashlib
import json
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from prooflane.storage import audit_files, compare_sqlite_snapshots


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "a.txt").write_bytes(b"public fixture")
        (root / "b.txt").write_bytes(b"public fixture")
        (root / "unique.txt").write_bytes(b"other")
        files = audit_files(root, ["a.txt", "b.txt", "unique.txt"], protected=["a.txt"])
        old, new = root / "old.db", root / "new.db"
        with closing(sqlite3.connect(old)) as db:
            db.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, label TEXT)")
            db.execute("INSERT INTO sample VALUES (1, 'one')")
            db.commit()
        shutil.copyfile(old, new)
        with closing(sqlite3.connect(new)) as db:
            db.execute("INSERT INTO sample VALUES (2, 'two')")
            db.commit()
        snapshots = compare_sqlite_snapshots(root, old.name, new.name, sha(old), sha(new))
        print(json.dumps({"files": files, "snapshots": snapshots}, indent=2))


if __name__ == "__main__": main()
