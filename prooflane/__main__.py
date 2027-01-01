"""Offline CLI. All commands are read-only; results are JSON on stdout."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .core import Catalog, compare_manifests, preflight
from .storage import audit_files, compare_sqlite_snapshots
from .work import select_scope, work_status


def _read(filename):
    def reject_duplicate(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result
    with open(filename, encoding="utf-8-sig") as f:
        return json.load(f, object_pairs_hook=reject_duplicate)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("compile", help="group jobs by reusable component bundles")
    p.add_argument("catalog"); p.add_argument("jobs"); p.add_argument("--root", type=Path)
    p = sub.add_parser("compare", help="check directional manifest compatibility")
    p.add_argument("first"); p.add_argument("second")
    p = sub.add_parser("preflight", help="verify local bytes and a declared review gate")
    p.add_argument("manifest"); p.add_argument("--root", type=Path, required=True)
    p.add_argument("--phase", choices=("before", "after"), default="before"); p.add_argument("--gate")
    p = sub.add_parser("work", help="summarize explicit work-cycle events")
    p.add_argument("events"); p.add_argument("--now", default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--stale-minutes", type=int, default=20)
    p = sub.add_parser("scope", help="select unclaimed IDs where inventory is complete")
    p.add_argument("plan"); p.add_argument("inventory")
    p = sub.add_parser("storage", help="audit explicitly scoped local files without changes")
    p.add_argument("scope"); p.add_argument("--root", type=Path, required=True)
    p = sub.add_parser("snapshots", help="compare caller-declared closed SQLite snapshots")
    p.add_argument("pair"); p.add_argument("--root", type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        if a.command == "compile": result = Catalog(_read(a.catalog)).compile(_read(a.jobs), a.root)
        elif a.command == "compare": result = compare_manifests(_read(a.first), _read(a.second))
        elif a.command == "preflight": result = preflight(a.root, _read(a.manifest), a.phase, _read(a.gate) if a.gate else None)
        elif a.command == "work": result = work_status(_read(a.events), a.now, a.stale_minutes)
        elif a.command == "storage":
            scope = _read(a.scope)
            result = audit_files(a.root, scope["paths"], scope.get("protected"), scope.get("active"))
        elif a.command == "snapshots":
            pair = _read(a.pair)
            result = compare_sqlite_snapshots(a.root, pair["baseline"], pair["candidate"],
                                              pair["baseline_sha"], pair["candidate_sha"])
        else: result = select_scope(_read(a.plan), _read(a.inventory))
        print(json.dumps(result, indent=2, ensure_ascii=True))
        if a.command == "preflight" and (not result["bytes_match"] or (a.gate and not result["declared_gate_matches"])):
            return 2
        return 0
    except (ValueError, OSError, TypeError, KeyError) as exc:
        print(f"Prooflane: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
