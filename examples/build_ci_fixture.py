"""Regenerate the public synthetic fixture after deliberately editing its text files."""
import hashlib
import json
from pathlib import Path

from prooflane.core import canonical_sha, normalize_manifest


HERE = Path(__file__).with_name("ci_project")


def sha(name):
    return hashlib.sha256((HERE / name).read_bytes()).hexdigest()


def write(name, value):
    (HERE / name).write_bytes((json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def main():
    core, old, new, notes = (sha(n) for n in
                             ("core.txt", "renderer.txt", "renderer-next.txt", "notes-next.txt"))
    write("catalog.json", {"schema_version": 1, "components": [
        {"id": "core", "pins": {"core.txt": core}},
        {"id": "renderer", "depends_on": ["core"], "pins": {"renderer.txt": old}}],
        "recipes": {"render": ["renderer"]}})
    write("jobs.json", [{"id": "page-1", "recipe": "render"},
                        {"id": "page-2", "recipe": "render"}])
    a = {"schema_version": 1, "task_id": "release-a", "author": "builder-a", "ids": ["page-1"],
         "files": {"renderer.txt": {"before": old, "after": new}},
         "dependencies": {"core.txt": core}}
    b = {"schema_version": 1, "task_id": "release-b", "author": "builder-b", "ids": ["page-2"],
         "files": {"notes.txt": {"before": None, "after": notes}},
         "dependencies": {"renderer.txt": new}}
    stale = dict(b, task_id="release-stale", dependencies={"renderer.txt": old})
    for label, manifest in (("a", a), ("b", b), ("stale", stale)):
        write(f"release-{label}.json", manifest)
        write(f"review-{label}.json", {"task_id": manifest["task_id"],
             "reviewer": f"reviewer-{label}", "verdict": "PASS",
             "manifest_sha": canonical_sha(normalize_manifest(manifest))})


if __name__ == "__main__":
    main()
