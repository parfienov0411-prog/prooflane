"""Synthetic exact-evidence and fixture-startup exercise."""
import hashlib
import json
import tempfile
from pathlib import Path

from prooflane.evidence import match_evidence, plan_fixtures


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def run():
    identity = {"schema_version": 1, "source_sha": sha(b"source"),
                "manifest_sha": sha(b"manifest"), "dependency_sha": sha(b"dependency"),
                "suite_sha": sha(b"test suite"), "harness_sha": sha(b"harness"),
                "fixture_sha": sha(b"fixture"), "environment_sha": sha(b"environment"),
                "scope_ids": ["job-a", "job-b"], "input_pins": {"source.txt": sha(b"source")}}
    record = {"schema_version": 1, "id": "run-1", "identity": identity,
              "verdict": "PASS", "review": {"reviewer": "reviewer", "verdict": "PASS"},
              "artifacts": {"report.txt": sha(b"test report")}}
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        (root / "source.txt").write_bytes(b"source")
        (root / "report.txt").write_bytes(b"test report")
        matched = match_evidence(identity, [record], root)["status"]
        changed = dict(identity, dependency_sha=sha(b"changed dependency"))
        stale = match_evidence(changed, [record], root)["status"]
        blocked = match_evidence(identity, [record, dict(record, id="hold-1", verdict="HOLD")], root)["status"]
        (root / "report.txt").write_bytes(b"tampered")
        tampered = match_evidence(identity, [record], root)["status"]
    jobs = [{"id": jid, "identity": identity,
             "reset": {"protocol_sha": sha(b"reset protocol"), "declared": True}}
            for jid in identity["scope_ids"]]
    startup = plan_fixtures(jobs)
    return {"match": matched, "changed_dependency": stale, "negative": blocked,
            "tampered_artifact": tampered, "startup_count": startup["startup_count"],
            "job_count": startup["job_count"],
            "note": "Synthetic candidate lookup. No authenticated review, test skipping or deployment."}


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
