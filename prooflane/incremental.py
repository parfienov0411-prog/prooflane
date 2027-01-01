"""Read-only incremental impact planning and bounded in-memory result reuse."""
from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict, defaultdict, deque
from pathlib import Path
from typing import Any

from .core import Catalog, identifier, read_pin, relative_path, unique_ids
from .evidence import check_input_pins, identity_sha, normalize_identity


def plan_impact(before: dict, after: dict, jobs: list[dict], changed_paths: list[str] | None = None,
                root: Path | None = None) -> dict:
    """Find jobs affected by declared component/recipe changes and current pin drift.

    Unknown changed paths conservatively invalidate all jobs. This is a plan,
    not permission to skip independent tests or a release preflight.
    """
    old, new = Catalog(before), Catalog(after)
    if not isinstance(jobs, list):
        raise ValueError("Expected job list")
    if changed_paths is not None and not isinstance(changed_paths, list):
        raise ValueError("Expected changed path list")
    paths = [relative_path(p) for p in (changed_paths or [])]
    if len(set(p.casefold() for p in paths)) != len(paths):
        raise ValueError("Duplicate changed path")
    changed = {cid for cid in set(old.components) | set(new.components)
               if old.components.get(cid) != new.components.get(cid)}
    owners = defaultdict(set)
    for catalog in (old, new):
        for cid, row in catalog.components.items():
            for key in row["pins"]:
                owners[key].add(cid)
    unknown_paths = []
    for path in paths:
        key = path.casefold()
        matched = {cid for pin, ids in owners.items()
                   if pin == key or pin.startswith(key + "/") or key.startswith(pin + "/")
                   for cid in ids}
        if matched:
            changed.update(matched)
        else:
            unknown_paths.append(path)
    pin_mismatches = []
    if root is not None:
        expected = {}
        for cid, row in new.components.items():
            for key, (path, sha) in row["pins"].items():
                if key in expected and expected[key][1] != sha:
                    changed.update(owners[key])
                    pin_mismatches.append(path)
                else:
                    expected[key] = (path, sha)
        for key, (path, sha) in expected.items():
            try:
                first, last = read_pin(root, path), read_pin(root, path)
                if first != sha or last != sha:
                    changed.update(owners[key])
                    pin_mismatches.append(path)
            except (OSError, ValueError):
                changed.update(owners[key])
                pin_mismatches.append(path)
    reverse = defaultdict(set)
    for catalog in (old, new):
        for cid, row in catalog.components.items():
            for dep in row["depends_on"]:
                reverse[dep].add(cid)
    affected = set(changed)
    queue = deque(changed)
    while queue:
        for dependent in reverse[queue.popleft()]:
            if dependent not in affected:
                affected.add(dependent)
                queue.append(dependent)
    affected_jobs, unchanged_jobs, seen = [], [], set()
    for job in jobs:
        if not isinstance(job, dict) or set(job) not in ({"id", "recipe"}, {"id", "recipe", "components"}):
            raise ValueError("Invalid impact job")
        jid, recipe = identifier(job.get("id")), identifier(job.get("recipe"))
        if jid in seen:
            raise ValueError("Duplicate impact job")
        seen.add(jid)
        extras = unique_ids(job.get("components", []))
        closures = []
        unresolved = False
        for catalog in (old, new):
            try:
                closures.append(set(catalog.closure(sorted(set(catalog.recipes[recipe]) | set(extras)))))
            except (KeyError, ValueError):
                unresolved = True
                closures.append(set())
        if (unknown_paths or unresolved or old.recipes.get(recipe) != new.recipes.get(recipe)
                or closures[0] != closures[1] or (closures[0] | closures[1]) & affected):
            affected_jobs.append(jid)
        else:
            unchanged_jobs.append(jid)
    return {"changed_components": sorted(changed), "affected_components": sorted(affected),
            "affected_job_ids": sorted(affected_jobs), "unchanged_job_ids": sorted(unchanged_jobs),
            "unknown_paths": sorted(unknown_paths), "pin_mismatches": sorted(set(pin_mismatches)),
            "pin_check": "CHECKED" if root is not None else "NOT_CHECKED",
            "note": "Unchanged jobs are planning results, not authenticated evidence or skipped tests."}


class ContentCache:
    """Thread-safe, byte-bounded LRU of JSON values under the shared evidence identity.

    Values are stored as immutable bytes and decoded afresh on each hit. No
    persistence, release decision, test suppression or hidden file mutation.
    """

    def __init__(self, *, max_bytes: int = 1024 * 1024, max_entries: int = 128):
        if type(max_bytes) is not int or max_bytes <= 0 or type(max_entries) is not int or max_entries <= 0:
            raise ValueError("Positive cache limits required")
        self.max_bytes, self.max_entries = max_bytes, max_entries
        self._entries: OrderedDict[str, tuple[bytes, str, int]] = OrderedDict()
        self._bytes = 0
        self._lock = threading.RLock()

    def put(self, identity: dict, value: Any, root: Path) -> str:
        normalized = normalize_identity(identity)
        if any(state != "MATCH" for state in check_input_pins(normalized, root).values()):
            return "INPUT_INVALID"
        try:
            raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                             allow_nan=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ValueError("Cache value must be finite JSON") from exc
        if len(raw) > self.max_bytes:
            return "TOO_LARGE"
        key = identity_sha(normalized)
        checksum = hashlib.sha256(raw).hexdigest()
        with self._lock:
            prior = self._entries.pop(key, None)
            if prior is not None:
                self._bytes -= prior[2]
            self._entries[key] = (raw, checksum, len(raw))
            self._bytes += len(raw)
            while len(self._entries) > self.max_entries or self._bytes > self.max_bytes:
                _, removed = self._entries.popitem(last=False)
                self._bytes -= removed[2]
        return "STORED"

    def get(self, identity: dict, root: Path) -> dict:
        normalized = normalize_identity(identity)
        if any(state != "MATCH" for state in check_input_pins(normalized, root).values()):
            return {"status": "INPUT_INVALID", "value": None}
        key = identity_sha(normalized)
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                return {"status": "MISS", "value": None}
            raw, checksum, length = item
            if hashlib.sha256(raw).hexdigest() != checksum:
                self._bytes -= length
                del self._entries[key]
                return {"status": "INVALID_ENTRY", "value": None}
            self._entries.move_to_end(key)
            value = json.loads(raw)
        if any(state != "MATCH" for state in check_input_pins(normalized, root).values()):
            return {"status": "INPUT_INVALID", "value": None}
        return {"status": "HIT", "value": value}

    def stats(self) -> dict:
        with self._lock:
            return {"entries": len(self._entries), "bytes": self._bytes,
                    "max_entries": self.max_entries, "max_bytes": self.max_bytes}
