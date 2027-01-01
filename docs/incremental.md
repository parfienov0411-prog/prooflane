# Incremental impact and bounded cache

The public synthetic example changes one shared input. Two dependent jobs become affected while an unrelated documentation job remains unchanged. The cache returns a decoded copy on an exact hit and rejects the old entry after file bytes change:

```sh
python -m examples.incremental
python -m unittest discover -s tests -v
```

`plan_impact(before_catalog, after_catalog, jobs, changed_paths=None, root=None)` uses the existing version-1 component catalog. It compares component declarations, checks explicit changed paths, builds reverse dependencies from both catalogs, and reports affected components and job IDs. With `root`, it rehashes declared current pins twice. An undeclared changed path conservatively affects every job. Without `root`, the report says `NOT_CHECKED` and cannot claim local byte validity. A job whose recipe is unresolved or changed is affected. Its unchanged list is a planning result, never permission to skip independent tests.

The CLI form is `python -m prooflane impact before.json after.json jobs.json --root checkout`. Add `--changed-paths paths.json` for a JSON array of changed relative paths. Impact jobs use `id`, `recipe` and optional `components` fields from the existing jobs format; this planner does not compare job-specific parameters across versions. A caller must separately fingerprint changed job specifications.

`ContentCache(max_bytes=..., max_entries=...)` is an optional in-process LRU for finite JSON values. `put(identity, value, root)` and `get(identity, root)` use the same complete evidence identity as [exact evidence reuse](evidence-reuse.md), including input pins. Current input bytes are rehashed rather than trusted by size or mtime. Stored bytes are immutable; every hit decodes a fresh object. Entries have a checksum, are bounded by byte size and count, and are protected by a lock for concurrent callers. This starter has no disk persistence, hidden filesystem writes or global cache. Callers must never place private answers or personal data in it unless their own process explicitly permits that storage.

The example shows structural invalidation and a synthetic cache hit. It does not measure a production speedup, suppress tests, prove semantic compatibility, authenticate review, or authorize deployment. Repeat actual workload measurements before making performance claims.
