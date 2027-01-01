"""Conservative read-only storage and closed SQLite snapshot evidence."""
from __future__ import annotations

import json
import sqlite3
import stat
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from .core import _linked, digest, read_pin, relative_path


def audit_files(root: Path, paths: list[str], protected: list[str] | None = None,
                active: list[str] | None = None) -> dict:
    """Audit only explicitly named files. No inventory completeness assumption."""
    if not isinstance(paths, list) or not isinstance(protected or [], list) or not isinstance(active or [], list):
        raise ValueError("Expected path lists")
    selected = [relative_path(p) for p in paths]
    if len(set(p.casefold() for p in selected)) != len(selected):
        raise ValueError("Duplicate scoped path")
    protected = {relative_path(p) for p in (protected or [])}
    active = {relative_path(p) for p in (active or [])}
    if (protected | active) - set(selected):
        raise ValueError("Flags must refer to scoped paths")
    root = Path(root).resolve(strict=True)
    rows, by_hash, seen_inodes = [], defaultdict(list), set()
    physical_total = 0
    physical_known = True
    for path in selected:
        target = root / path
        try:
            s = target.lstat()
            if _linked(s) or not stat.S_ISREG(s.st_mode):
                raise ValueError("Not a regular unlinked file")
            first, last = read_pin(root, path), read_pin(root, path)
            if first is None or first != last:
                raise ValueError("File changed during scan")
            end = target.lstat()
            if _linked(end) or (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) != (
                    end.st_dev, end.st_ino, end.st_size, end.st_mtime_ns):
                raise ValueError("File changed during scan")
            inode = (s.st_dev, s.st_ino)
            hardlink_alias = inode in seen_inodes
            seen_inodes.add(inode)
            physical = s.st_blocks * 512 if hasattr(s, "st_blocks") else None
            if physical is None:
                physical_known = False
            elif not hardlink_alias:
                physical_total += physical
            row = {"path": path, "status": "HASHED", "sha256": first, "logical_bytes": s.st_size,
                   "physical_bytes": physical, "hardlink_alias": hardlink_alias,
                   "usage": "PROTECTED" if path in protected else "ACTIVE" if path in active else "UNKNOWN"}
            by_hash[first].append((path, inode))
        except (OSError, ValueError):
            row = {"path": path, "status": "MISSING_OR_UNREADABLE", "usage": "UNKNOWN"}
        rows.append(row)
    groups = []
    duplicates = set()
    for sha, members in sorted(by_hash.items()):
        if len({inode for _, inode in members}) < 2:
            continue
        names = sorted(path for path, _ in members)
        duplicates.update(names)
        survivor = sorted(names, key=lambda p: (p not in protected, p not in active, p))[0]
        groups.append({"sha256": sha, "paths": names, "named_survivor": survivor,
                       "status": "PROTECTED_OR_ACTIVE" if any(p in protected or p in active for p in names)
                       else "UNKNOWN_USAGE"})
    for row in rows:
        if row["status"] == "HASHED":
            row["data_status"] = ("DUPLICATE_BYTES" if row["path"] in duplicates else
                                  "HARDLINK_ALIAS" if row["hardlink_alias"] else "UNIQUE_BYTES")
    return {"files": sorted(rows, key=lambda row: (-row.get("logical_bytes", -1), row["path"])),
            "duplicates": groups, "logical_bytes": sum(row.get("logical_bytes", 0) for row in rows),
            "physical_bytes": physical_total if physical_known else None,
            "physical_status": "MEASURED" if physical_known else "UNSUPPORTED",
            "inventory": "EXPLICIT_PATHS_ONLY",
            "note": "Named survivor is a reference for review, never a deletion recommendation."}


def _snapshot(path: Path, max_rows: int) -> tuple:
    uri = path.as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("SQLite integrity failed")
        schema = db.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall()
        tables = [name for kind, name, _, _ in schema if kind == "table" and not name.startswith("sqlite_")]
        rows = {}
        count = 0
        for name in tables:
            quoted = '"' + name.replace('"', '""') + '"'
            entries = Counter()
            for record in db.execute("SELECT * FROM " + quoted):
                count += 1
                if count > max_rows:
                    raise ValueError("Snapshot row limit exceeded")
                values = [{"blob": value.hex()} if isinstance(value, bytes) else value for value in record]
                entries[json.dumps(values, sort_keys=True, ensure_ascii=False, allow_nan=False)] += 1
            rows[name] = entries
        return schema, rows, {name: sum(counter.values()) for name, counter in rows.items()}


def _sidecar_exists(path: Path) -> bool:
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def compare_sqlite_snapshots(root: Path, baseline: str, candidate: str,
                             baseline_sha: str, candidate_sha: str, max_rows: int = 100000) -> dict:
    """Check a caller-declared closed pair; sidecars and drift force rejection."""
    baseline, candidate = relative_path(baseline), relative_path(candidate)
    baseline_sha, candidate_sha = digest(baseline_sha), digest(candidate_sha)
    if baseline == candidate or type(max_rows) is not int or max_rows <= 0:
        raise ValueError("Invalid snapshot pair or row limit")
    root = Path(root).resolve(strict=True)
    paths = [root / baseline, root / candidate]
    sidecars = [str(p) for path in paths for suffix in ("-wal", "-shm", "-journal")
                if _sidecar_exists(p := Path(str(path) + suffix))]
    if sidecars:
        return {"status": "REJECTED_SIDECAR", "sidecars": [Path(p).name for p in sidecars]}
    expected = [baseline_sha, candidate_sha]
    try:
        if [read_pin(root, baseline), read_pin(root, candidate)] != expected:
            return {"status": "STALE_PIN"}
        before, after = [_snapshot(path, max_rows) for path in paths]
        if [read_pin(root, baseline), read_pin(root, candidate)] != expected:
            return {"status": "STALE_PIN"}
    except (OSError, ValueError, sqlite3.DatabaseError):
        return {"status": "UNREADABLE_OR_UNSUPPORTED"}
    if any(_sidecar_exists(Path(str(path) + suffix)) for path in paths for suffix in ("-wal", "-shm", "-journal")):
        return {"status": "REJECTED_SIDECAR"}
    if before[0] != after[0]:
        return {"status": "SCHEMA_CHANGED", "baseline_rows": before[2], "candidate_rows": after[2]}
    missing = {name: sum((counter - after[1][name]).values()) for name, counter in before[1].items()}
    preserved = all(count == 0 for count in missing.values())
    return {"status": "PRESERVED_ROWS_CANDIDATE" if preserved else "ROWS_MISSING",
            "baseline_rows": before[2], "candidate_rows": after[2], "missing_rows": missing,
            "note": "Caller declares closed snapshots; process inactivity and recoverability are not proven. No deletion advice."}
