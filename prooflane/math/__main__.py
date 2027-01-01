"""Offline exact mathematics CLI; JSON inputs and outputs only."""
import argparse
import json
import sys
from pathlib import Path

from .core import DomainError, evaluate, generate_linear, verify


def _read(path):
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise DomainError("duplicate JSON key")
            value[key] = item
        return value
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("solve")
    p.add_argument("spec")
    p = commands.add_parser("verify")
    p.add_argument("spec")
    p.add_argument("answer")
    p = commands.add_parser("generate-linear")
    p.add_argument("seed", type=int)
    args = parser.parse_args(argv)
    try:
        if args.command == "solve": result = evaluate(_read(args.spec))
        elif args.command == "verify": result = verify(_read(args.spec), _read(args.answer))
        else: result = generate_linear(args.seed)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (DomainError, OSError, json.JSONDecodeError) as exc:
        print(f"Prooflane Math: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
