"""Local, declared capability lookup and syntactic Python symbol inventory."""
from __future__ import annotations

import ast
from pathlib import Path

from .core import Catalog, identifier, read_pin, relative_path, unique_ids


def discover(catalog: dict, query: dict, root: Path | None = None) -> dict:
    """Return declarations, not an inference of semantic compatibility."""
    graph = Catalog(catalog)
    if not isinstance(query, dict) or set(query) - {"capability", "input", "text"}:
        raise ValueError("Invalid discovery query")
    capability = identifier(query["capability"]) if "capability" in query else None
    input_type = identifier(query["input"]) if "input" in query else None
    words = query.get("text", "")
    if not isinstance(words, str) or len(words) > 160:
        raise ValueError("Invalid query text")
    tokens = words.casefold().split()
    if not (capability or tokens):
        raise ValueError("Capability or text required")
    rows = []
    for item in catalog["components"]:
        cid = identifier(item["id"])
        caps = unique_ids(item.get("capabilities", []))
        inputs = unique_ids(item.get("supported_inputs", []))
        if capability and capability not in caps:
            continue
        searchable = " ".join([cid, item.get("interface", ""), *caps, *inputs]).casefold()
        if tokens and not all(token in searchable for token in tokens):
            continue
        closure = graph.closure([cid])
        pins = {}
        for dep in closure:
            for path, sha in graph.components[dep]["pins"].values():
                if path in pins and pins[path] != sha:
                    raise ValueError("Conflicting declared pins")
                pins[path] = sha
        tests = item.get("tests", [])
        if not isinstance(tests, list) or len(set(tests)) != len(tests):
            raise ValueError("Invalid tests")
        tests = [relative_path(path) for path in tests]
        version, interface = item.get("version"), item.get("interface")
        if version is not None and (not isinstance(version, str) or not version):
            raise ValueError("Invalid version")
        if interface is not None and (not isinstance(interface, str) or not interface):
            raise ValueError("Invalid interface")
        status = "DECLARED" if version and interface and caps and pins and tests else "INCOMPLETE"
        if input_type and input_type not in inputs:
            status = "UNSUPPORTED_INPUT"
        elif root is not None and pins:
            observed = {}
            for path, expected in sorted(pins.items()):
                try:
                    first, last = read_pin(root, path), read_pin(root, path)
                    observed[path] = "MATCH" if first == last == expected else "STALE_PIN"
                except (OSError, ValueError):
                    observed[path] = "UNREADABLE"
            if any(value != "MATCH" for value in observed.values()):
                status = "STALE_PIN"
            elif status == "DECLARED":
                status = "ELIGIBLE_DECLARATION"
        rows.append({"id": cid, "version": version, "interface": interface,
                     "capabilities": caps, "supported_inputs": inputs, "tests": tests,
                     "closure": closure, "pins": dict(sorted(pins.items())), "status": status})
    rows.sort(key=lambda row: row["id"])
    eligible = [row for row in rows if row["status"] == "ELIGIBLE_DECLARATION"]
    return {"candidates": rows, "status": ("NO_DECLARATION" if not rows else
            "AMBIGUOUS" if len(eligible) > 1 else "ONE_ELIGIBLE_DECLARATION" if eligible else
            "NO_VERIFIED_CANDIDATE"),
            "note": "Text matches declarations only; eligibility is not semantic compatibility or acceptance."}


def symbol_index(root: Path, paths: list[str]) -> dict:
    """Index explicitly selected local Python files; never sends source externally."""
    if not isinstance(paths, list):
        raise ValueError("Expected paths")
    selected = [relative_path(p) for p in paths]
    if len(set(p.casefold() for p in selected)) != len(selected):
        raise ValueError("Duplicate path")
    root = Path(root).resolve(strict=True)
    rows = []
    for path in selected:
        if not path.endswith(".py"):
            raise ValueError("Only Python source is supported")
        try:
            first = read_pin(root, path)
            if first is None:
                rows.append({"path": path, "status": "MISSING", "symbols": []}); continue
            source = (root / path).read_bytes()
            last = read_pin(root, path)
            if first != last:
                rows.append({"path": path, "status": "STALE", "symbols": []}); continue
            tree = ast.parse(source, filename=path)
        except SyntaxError as exc:
            rows.append({"path": path, "status": "PARSE_ERROR", "line": exc.lineno, "symbols": []}); continue
        except (OSError, ValueError, UnicodeError):
            rows.append({"path": path, "status": "UNREADABLE", "symbols": []}); continue
        symbols = []
        def walk(body, prefix=""):
            for node in body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = prefix + node.name
                    symbols.append({"name": name, "kind": ("class" if isinstance(node, ast.ClassDef) else
                                    "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function"),
                                    "line": node.lineno, "end_line": node.end_lineno})
                    walk(node.body, name + ".")
        walk(tree.body)
        rows.append({"path": path, "status": "INDEXED", "sha256": first, "symbols": symbols})
    return {"files": rows, "note": "AST declarations only; no resolved call graph or semantic compatibility."}
