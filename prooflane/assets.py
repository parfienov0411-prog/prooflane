"""Read-only map of declared local web asset references."""
from __future__ import annotations

import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, urlsplit

from .core import read_pin, relative_path


class _HTMLRefs(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs = []

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "script" and data.get("src"):
            self.refs.append(("script", data["src"], self.getpos()[0]))
        elif tag == "link" and data.get("href") and data.get("rel", "").lower() in ("stylesheet", "preload", "modulepreload"):
            self.refs.append(("link", data["href"], self.getpos()[0]))
        elif tag in ("img", "source") and data.get("src"):
            self.refs.append((tag, data["src"], self.getpos()[0]))


def _resolve(owner: str, raw: str) -> tuple[str | None, str | None, str]:
    parts = urlsplit(raw.strip())
    if parts.scheme or parts.netloc or raw.startswith("//") or raw.startswith("data:"):
        return None, None, "EXTERNAL_OR_DATA"
    path = parts.path.lstrip("/") if parts.path.startswith("/") else str(PurePosixPath(owner).parent / parts.path)
    try:
        path = relative_path(path)
    except ValueError:
        return None, None, "UNSAFE_OR_UNSUPPORTED_PATH"
    versions = parse_qs(parts.query).get("v", [])
    return path, versions[0] if len(versions) == 1 else None, "LOCAL"


def map_assets(root: Path, entrypoints: list[str]) -> dict:
    if not isinstance(entrypoints, list) or not entrypoints:
        raise ValueError("Explicit entrypoints required")
    entries = [relative_path(p) for p in entrypoints]
    if len(set(p.casefold() for p in entries)) != len(entries) or any(not p.endswith(".html") for p in entries):
        raise ValueError("Duplicate or non-HTML entrypoint")
    root = Path(root).resolve(strict=True)
    refs, files, script_order = [], {}, {}

    def read(path):
        if path in files:
            return files[path]
        try:
            first = read_pin(root, path)
            if first is None:
                result = {"status": "MISSING", "sha256": None}
            else:
                data = (root / path).read_bytes()
                last = read_pin(root, path)
                result = {"status": "PINNED" if first == last else "STALE", "sha256": first if first == last else None,
                          "bytes": data if first == last else None}
        except (OSError, ValueError):
            result = {"status": "UNREADABLE", "sha256": None}
        files[path] = result
        return result

    def add(owner, kind, raw, line, confidence):
        path, version, status = _resolve(owner, raw)
        row = {"owner": owner, "kind": kind, "raw": raw, "line": line, "confidence": confidence,
               "path": path, "version_label": version, "status": status}
        if path is not None:
            item = read(path)
            row["status"] = item["status"]
            row["sha256"] = item["sha256"]
            row["version_status"] = ("NONE" if version is None else
                                     "BYTE_PREFIX_MATCH" if item["sha256"] and len(version) >= 8
                                     and item["sha256"].startswith(version.lower()) else "UNVERIFIED_LABEL")
        refs.append(row)

    for entry in entries:
        item = read(entry)
        if item["status"] != "PINNED":
            continue
        parser = _HTMLRefs()
        parser.feed(item["bytes"].decode("utf-8-sig"))
        script_order[entry] = []
        for kind, raw, line in parser.refs:
            add(entry, kind, raw, line, "HTML_REFERENCE")
            if kind == "script": script_order[entry].append(raw)
    # CSS and JS references are lexical only; imports are not resolved call graphs.
    scanned = set()
    for row in list(refs):
        path = row["path"]
        if path in scanned or path is None or files[path]["status"] != "PINNED":
            continue
        scanned.add(path)
        if path.endswith(".css"):
            body = files[path]["bytes"].decode("utf-8-sig")
            for match in re.finditer(r"url\(\s*['\"]?([^)'\"\s]+)", body):
                add(path, "css-url", match.group(1), body.count("\n", 0, match.start()) + 1, "LEXICAL_HINT")
        elif path.endswith(".js"):
            body = files[path]["bytes"].decode("utf-8-sig")
            for match in re.finditer(r"\bimport\s*(?:[^;'\"]*?\sfrom\s*)?['\"]([^'\"]+)['\"]", body):
                add(path, "js-import", match.group(1), body.count("\n", 0, match.start()) + 1, "UNVERIFIED_LEXICAL_HINT")
    duplicates = {path: count for path, count in Counter(row["path"] for row in refs if row["path"]).items() if count > 1}
    for path, item in files.items():
        if item["status"] == "PINNED":
            try:
                if read_pin(root, path) != item["sha256"]:
                    item["status"] = "STALE"; item["sha256"] = None
            except (OSError, ValueError):
                item["status"] = "STALE"; item["sha256"] = None
    for row in refs:
        if row["path"] is not None and files[row["path"]]["status"] == "STALE":
            row["status"] = "STALE"; row["sha256"] = None; row["version_status"] = "UNVERIFIED_LABEL"
    for item in files.values(): item.pop("bytes", None)
    return {"files": dict(sorted(files.items())), "references": refs, "duplicate_references": duplicates,
            "script_order": script_order, "note": "Order is observed HTML order, not a proof of lazy-load safety. No source is sent externally."}
