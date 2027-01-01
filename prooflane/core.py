"""Deterministic component planning and byte-level release preflight.

Inputs are declarations, not authenticated approvals. No install or mutation.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Any


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                     allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def identifier(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/+-]{0,159}", value):
        raise ValueError("Invalid identifier")
    return value


def digest(value: Any, *, allow_missing: bool = False) -> str | None:
    if value is None and allow_missing:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError("Expected lowercase SHA-256")
    return value


def relative_path(value: Any) -> str:
    # Portable subset: reject absolute paths, traversal, NTFS streams, DOS devices,
    # aliases from trailing dots/spaces, and control characters.
    if not isinstance(value, str) or not value or len(value) > 500:
        raise ValueError("Invalid relative path")
    for part in value.split("/"):
        if (part in ("", ".", "..") or not re.fullmatch(r"[A-Za-z0-9_.-]+", part)
                or part.endswith(".") or part.casefold() == ".git"
                or re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", part.split(".")[0])):
            raise ValueError("Unsafe relative path")
    return value


def unique_ids(values: Any) -> list[str]:
    if not isinstance(values, list):
        raise ValueError("Expected list of identifiers")
    result = [identifier(v) for v in values]
    if len(set(result)) != len(result):
        raise ValueError("Duplicate identifier")
    return result


def _object(value: Any) -> dict:
    if not isinstance(value, dict):
        raise ValueError("Expected object")
    return value


def _path_map(source: Any, parse) -> dict:
    result = {}
    for path, value in _object(source).items():
        path = relative_path(path)
        key = path.casefold()
        if key in result:
            raise ValueError("Case-insensitive path collision")
        result[key] = (path, parse(value))
    return result


def _stat_version(s: Any) -> tuple:
    # Windows path metadata and handle metadata can expose different change
    # times until a write handle closes. Compare identity, size and mtime
    # there; on POSIX also compare ctime. Callers independently rehash bytes.
    identity = (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
    return identity if os.name == "nt" else (*identity, s.st_ctime_ns)


def _linked(s: Any) -> bool:
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, "st_file_attributes", 0) & 0x400)


def read_pin(root: Path, relative: str) -> str | None:
    """Stream a regular file, reject links/reparse points, detect ordinary drift.

    None means absent. For adversarial concurrent file mutation use an immutable
    checkout or OS-enforced isolation; metadata checks are not a security sandbox.
    """
    relative = relative_path(relative)
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Root must be a directory")
    target = root
    parts = relative.split("/")
    for i, part in enumerate(parts):
        target = target / part
        try:
            info = target.lstat()
        except FileNotFoundError:
            return None
        if _linked(info):
            raise ValueError("Links and reparse points are not supported")
        if i < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise ValueError("Expected directory")
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Expected regular file")
    h = hashlib.sha256()
    with target.open("rb") as f:
        opened = os.fstat(f.fileno())
        if _stat_version(info) != _stat_version(opened):
            raise ValueError("File changed before read")
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
        last = os.fstat(f.fileno())
    current = target.lstat()
    if _linked(current) or _stat_version(info) != _stat_version(last) or _stat_version(info) != _stat_version(current):
        raise ValueError("File changed during read")
    return h.hexdigest()


class Catalog:
    """DAG of reusable components; recipes name sets of component roots."""

    def __init__(self, value: dict):
        value = _object(value)
        if value.get("schema_version") != 1:
            raise ValueError("Unsupported catalog version")
        self.components = {}
        for item in value.get("components", []):
            item = _object(item)
            key = identifier(item.get("id"))
            if key in self.components:
                raise ValueError("Duplicate component")
            self.components[key] = {"depends_on": unique_ids(item.get("depends_on", [])),
                                    "pins": _path_map(item.get("pins", {}), digest)}
        self.recipes = {}
        for key, roots in _object(value.get("recipes", {})).items():
            self.recipes[identifier(key)] = unique_ids(roots)
        self.closure(list(self.components))
        for roots in self.recipes.values():
            self.closure(roots)

    def closure(self, roots: list[str]) -> list[str]:
        ordered, visiting, done = [], set(), set()

        def visit(key):
            if key in visiting:
                raise ValueError("Component dependency cycle")
            if key in done:
                return
            if key not in self.components:
                raise ValueError("Unknown component: " + key)
            visiting.add(key)
            for dep in sorted(self.components[key]["depends_on"]):
                visit(dep)
            visiting.remove(key)
            done.add(key)
            ordered.append(key)

        for root in sorted(unique_ids(roots)):
            visit(root)
        return ordered

    def compile(self, jobs: list[dict], root: Path | None = None) -> dict:
        """Group jobs by exact component bundle; keep a distinct identity per job.

        Never executes jobs. If local pins are supplied, verify once per unique
        file and recheck at the end; a changed file invalidates its group.
        """
        if not isinstance(jobs, list):
            raise ValueError("Expected job list")
        groups, seen, first = {}, set(), {}
        for job in jobs:
            job = _object(job)
            jid, recipe = identifier(job.get("id")), identifier(job.get("recipe"))
            if jid in seen or recipe not in self.recipes:
                raise ValueError("Duplicate job or unknown recipe")
            seen.add(jid)
            ids = self.closure(sorted(set(self.recipes[recipe]) | set(unique_ids(job.get("components", [])))))
            pins = {}
            for cid in ids:
                for key, (path, sha) in self.components[cid]["pins"].items():
                    if key in pins and pins[key] != (path, sha):
                        raise ValueError("Conflicting component pins")
                    pins[key] = (path, sha)
            bundle = {"components": ids, "pins": {p: s for p, s in sorted(pins.values())}}
            bid = canonical_sha(bundle)
            group = groups.setdefault(bid, {**bundle, "bundle_sha": bid, "jobs": []})
            group["jobs"].append({"id": jid, "job_sha": canonical_sha({"bundle": bid, "spec": job})})
            if root is not None:
                for path, sha in pins.values():
                    if path not in first:
                        first[path] = read_pin(root, path)
        last = {p: read_pin(root, p) for p in first} if root is not None else {}
        for group in groups.values():
            group["mismatches"] = sorted(p for p, sha in group["pins"].items()
                                         if root is not None and (first[p] != sha or last[p] != sha))
            group["pin_status"] = ("UNKNOWN" if root is None or not group["pins"] else
                                   "MISMATCH" if group["mismatches"] else "MATCH")
            group["candidate_key"] = (group["bundle_sha"] if group["pin_status"] == "MATCH" else None)
        return {"groups": list(groups.values()), "job_count": len(seen), "distinct_files": len(first),
                "note": "Grouping and fingerprints are planning evidence, not execution or approval."}


def normalize_manifest(raw: dict) -> dict:
    raw = _object(raw)
    if raw.get("schema_version") != 1:
        raise ValueError("Unsupported manifest version")

    def write(value):
        value = _object(value)
        if set(value) != {"before", "after"}:
            raise ValueError("Expected exactly before and after")
        return {"before": digest(value["before"], allow_missing=True),
                "after": digest(value["after"], allow_missing=True)}

    writes = _path_map(raw.get("files", {}), write)
    deps = _path_map(raw.get("dependencies", {}), digest)
    if not writes or set(writes) & set(deps):
        raise ValueError("Need writes; unchanged dependency pins must not overlap writes")
    all_paths = sorted(set(writes) | set(deps))
    for i, p in enumerate(all_paths[:-1]):
        if any(q.startswith(p + "/") for q in all_paths[i+1:]):
            raise ValueError("File/directory collision in manifest")
    return {"schema_version": 1, "task_id": identifier(raw.get("task_id")),
            "author": identifier(raw.get("author")), "ids": sorted(unique_ids(raw.get("ids", []))),
            "files": {p: d for p, d in sorted(writes.values())},
            "dependencies": {p: d for p, d in sorted(deps.values())}}


def compare_manifests(first: dict, second: dict) -> dict:
    """Compare directional byte dependencies; not a lock or semantic check."""
    a, b = normalize_manifest(first), normalize_manifest(second)

    def direction(x, y):
        blockers, shared = [], []
        yw = {p.casefold(): (p, v) for p, v in y["files"].items()}
        yd = {p.casefold(): (p, v) for p, v in y["dependencies"].items()}
        for p, val in x["files"].items():
            key = p.casefold()
            if key in yw:
                shared.append(p)
                if val["after"] != yw[key][1]["before"]:
                    blockers.append({"path": p, "reason": "NEXT_BEFORE_MISMATCH"})
            if key in yd and val["after"] != yd[key][1]:
                blockers.append({"path": p, "reason": "NEXT_DEPENDENCY_CHANGED"})
            for target in set(yw) | set(yd):
                if target.startswith(key + "/") or key.startswith(target + "/"):
                    blockers.append({"path": p, "reason": "PATH_HIERARCHY_COLLISION"})
        return {"order": [x["task_id"], y["task_id"]], "shared_writes": sorted(shared),
                "blockers": blockers, "status": "RECOMPOSE" if blockers else "NO_DECLARED_CONFLICT"}

    return {"forward": direction(a, b), "reverse": direction(b, a),
            "shared_ids": sorted(set(a["ids"]) & set(b["ids"]))}


def preflight(root: Path, manifest: dict, phase: str, gate: dict | None = None) -> dict:
    """Read exact BEFORE or AFTER bytes and compare a self-declared review gate."""
    m = normalize_manifest(manifest)
    if phase not in ("before", "after"):
        raise ValueError("Phase must be before or after")
    expected = {p: v[phase] for p, v in m["files"].items()} | m["dependencies"]
    checks = {}
    for path, sha in expected.items():
        try:
            observed = read_pin(root, path)
            checks[path] = "MATCH" if observed == sha else "MISMATCH"
        except (OSError, ValueError):
            checks[path] = "UNREADABLE_OR_UNSTABLE"
    # Recheck after the pass to invalidate ordinary mid-scan drift.
    for path, sha in expected.items():
        if checks[path] != "MATCH":
            continue
        try:
            if read_pin(root, path) != sha:
                checks[path] = "MISMATCH"
        except (OSError, ValueError):
            checks[path] = "UNREADABLE_OR_UNSTABLE"
    mid = canonical_sha(m)
    ok = False
    if gate is not None:
        g = _object(gate)
        try:
            reviewer = identifier(g.get("reviewer"))
            ok = (reviewer.casefold() != m["author"].casefold() and g.get("verdict") == "PASS"
                  and g.get("manifest_sha") == mid and g.get("task_id") == m["task_id"])
        except ValueError:
            pass
    return {"task_id": m["task_id"], "manifest_sha": mid, "phase": phase, "checks": checks,
            "bytes_match": all(x == "MATCH" for x in checks.values()), "declared_gate_matches": ok,
            "note": "Not authenticated review, not a lock, and never permission to install."}
