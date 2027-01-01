"""Read-only, exact evidence candidate lookup and isolated fixture planning.

Matching declarations are candidates for human review, never authenticated
approval, permission to skip tests, or proof of fixture reset isolation.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .core import _object, _path_map, canonical_sha, digest, identifier, read_pin, unique_ids


IDENTITY_FIELDS = ("source_sha", "manifest_sha", "dependency_sha", "suite_sha",
                   "harness_sha", "fixture_sha", "environment_sha")
NEGATIVE = {"HOLD", "BLOCK", "FAIL"}


def normalize_identity(value: Any) -> dict:
    """All required dimensions are content identities supplied by the caller."""
    value = _object(value)
    if value.get("schema_version") != 1 or set(value) != set(IDENTITY_FIELDS) | {"schema_version", "scope_ids", "input_pins"}:
        raise ValueError("Invalid evidence identity v1")
    result = {field: digest(value[field]) for field in IDENTITY_FIELDS}
    result["scope_ids"] = sorted(unique_ids(value["scope_ids"]))
    pins = _path_map(value["input_pins"], digest)
    result["input_pins"] = {path: sha for path, sha in sorted(pins.values())}
    if not result["scope_ids"]:
        raise ValueError("Evidence identity requires scope IDs")
    if not pins:
        raise ValueError("Evidence identity requires input pins")
    return {"schema_version": 1, **result}


def identity_sha(value: Any) -> str:
    return canonical_sha(normalize_identity(value))


def normalize_record(value: Any) -> dict:
    value = _object(value)
    if value.get("schema_version") != 1 or set(value) != {"schema_version", "id", "identity", "verdict", "review", "artifacts"}:
        raise ValueError("Unsupported evidence record version")
    verdict = value.get("verdict")
    if verdict not in NEGATIVE | {"PASS"}:
        raise ValueError("Invalid evidence verdict")
    review = _object(value.get("review", {}))
    if set(review) != {"reviewer", "verdict"}:
        raise ValueError("Invalid review declaration")
    review_verdict = review.get("verdict")
    if review_verdict not in ("PASS", "HOLD", "BLOCK", "FAIL", "UNKNOWN"):
        raise ValueError("Invalid review verdict")
    reviewer = identifier(review.get("reviewer"))
    artifacts = _path_map(value.get("artifacts", {}), digest)
    if not artifacts:
        raise ValueError("Evidence record requires artifacts")
    return {"id": identifier(value.get("id")), "identity": normalize_identity(value.get("identity")),
            "verdict": verdict, "review": {"reviewer": reviewer, "verdict": review_verdict},
            "artifacts": {path: sha for path, sha in sorted(artifacts.values())}}


def check_input_pins(identity: dict, root: Path) -> dict[str, str]:
    """Rehash every declared input twice; metadata alone never validates a pin."""
    pins = normalize_identity(identity)["input_pins"]
    checks = {}
    for path, sha in pins.items():
        try:
            observed = read_pin(root, path)
            checks[path] = "MATCH" if observed == sha else "MISSING" if observed is None else "MISMATCH"
        except (OSError, ValueError):
            checks[path] = "UNREADABLE_OR_UNSTABLE"
    for path, sha in pins.items():
        if checks[path] != "MATCH":
            continue
        try:
            if read_pin(root, path) != sha:
                checks[path] = "MISMATCH"
        except (OSError, ValueError):
            checks[path] = "UNREADABLE_OR_UNSTABLE"
    return checks


def match_evidence(candidate: dict, records: list[dict], root: Path) -> dict:
    """Return a conservative lookup result; no tests are suppressed."""
    target = normalize_identity(candidate)
    target_sha = canonical_sha(target)
    if not isinstance(records, list):
        raise ValueError("Expected evidence record list")
    normalized = [normalize_record(row) for row in records]
    exact = [row for row in normalized if canonical_sha(row["identity"]) == target_sha]
    stale = [row["id"] for row in normalized if row["identity"]["scope_ids"] == target["scope_ids"]
             and canonical_sha(row["identity"]) != target_sha]
    status, record_id, artifacts, inputs = "MISSING", None, {}, check_input_pins(target, root)
    if any(row["verdict"] in NEGATIVE for row in exact):
        status = "BLOCKED_BY_NEGATIVE"
    elif any(value != "MATCH" for value in inputs.values()):
        status = "INPUT_INVALID"
    elif len(exact) > 1:
        status = "AMBIGUOUS"
    elif exact:
        row = exact[0]
        record_id = row["id"]
        if row["review"]["verdict"] != "PASS":
            status = "REVIEW_NOT_PASS"
        else:
            for path, sha in row["artifacts"].items():
                try:
                    observed = read_pin(root, path)
                    artifacts[path] = "MATCH" if observed == sha else "MISSING" if observed is None else "MISMATCH"
                except (OSError, ValueError):
                    artifacts[path] = "UNREADABLE_OR_UNSTABLE"
            # Recheck matching artifacts after the pass to catch ordinary drift.
            for path, sha in row["artifacts"].items():
                if artifacts[path] != "MATCH":
                    continue
                try:
                    if read_pin(root, path) != sha:
                        artifacts[path] = "MISMATCH"
                except (OSError, ValueError):
                    artifacts[path] = "UNREADABLE_OR_UNSTABLE"
            status = "CANDIDATE_REUSE" if all(v == "MATCH" for v in artifacts.values()) else "ARTIFACT_INVALID"
    elif stale:
        status = "STALE"
    return {"identity_sha": target_sha, "status": status, "record_id": record_id,
            "matching_record_ids": sorted(row["id"] for row in exact),
            "stale_record_ids": sorted(stale), "inputs": inputs, "artifacts": artifacts,
            "note": "A match is a read-only candidate; review declarations and non-file identities are caller supplied."}


def plan_fixtures(jobs: list[dict]) -> dict:
    """Group possible shared startups only under exact identity and reset declaration."""
    if not isinstance(jobs, list):
        raise ValueError("Expected fixture jobs")
    groups, seen = {}, set()
    for job in jobs:
        job = _object(job)
        if set(job) not in ({"id", "identity"}, {"id", "identity", "reset"}):
            raise ValueError("Invalid fixture job")
        jid = identifier(job.get("id"))
        if jid in seen:
            raise ValueError("Duplicate fixture job")
        seen.add(jid)
        identity = normalize_identity(job.get("identity"))
        if jid not in identity["scope_ids"]:
            raise ValueError("Fixture job missing from scope")
        shared = False
        if "reset" in job:
            reset = _object(job["reset"])
            if set(reset) != {"protocol_sha", "declared"} or reset["declared"] is not True:
                raise ValueError("Invalid reset declaration")
            reset_sha = digest(reset["protocol_sha"])
            shared = True
        else:
            reset_sha = None
        key = ("shared", canonical_sha({"identity": identity, "reset_sha": reset_sha})) if shared else ("fresh", jid)
        group = groups.setdefault(key, {"startup_key": key[1] if shared else None,
                                        "shared_startup_candidate": shared, "job_ids": []})
        group["job_ids"].append(jid)
    return {"groups": list(groups.values()), "job_count": len(seen), "startup_count": len(groups),
            "note": "Grouping is a proposal. Each ID still needs assertions and actual reset isolation."}
