# Prooflane

A small, dependency-free Python toolkit for coordinating shared software delivery. Plan reusable component bundles, check release compatibility using exact file hashes, and distinguish reported agent activity from unknown state.

## One capability, many applications

Prooflane grew from the engineering challenge of coordinating an interactive mathematics learning platform. The long-term product vision is an international tutoring service with personalized lessons, visual mathematics and game-inspired learning activities. This public project focuses on the reusable delivery infrastructure behind that ambition, not the private educational application.

A shared feature should be developed once, applied to all compatible work, reviewed against its actual dependencies, and counted as delivered only when verified. The same problem appears in many open-source and multi-contributor projects.

**New in 0.2:** [Versioned input schemas and a runnable CI integration](docs/ci-integration.md) show how another project can use exact hashes, compare two updates, and reject a stale dependency. The example uses only generated public fixture data.

**Explore the reproducible [education workflow](docs/education-workflow.md)**: 1,200 generated activities across three mathematical families, three component bundles, ten observed pin reads over five unique files, and a shared presentation change verified before and after. The [roadmap](ROADMAP.md) and [contribution guide](CONTRIBUTING.md) explain what we intend to develop in public.

**Optional mathematics toolkit:** [`prooflane.math`](docs/math-core.md) provides original exact-rational operations, linear equations and systems, proportions, quantities and basic statistics. It uses only Python's standard library and has no course content or application dependency.

**Optional lesson starter:** [`prooflane.lesson`](docs/lesson-sdk.md) compiles authored synthetic recipes against the existing component catalog and exposes a small inspect, answer, retry and undo/redo contract with a text renderer example.

## Why

Independent contributors (human or AI) often prepare changes against different versions of the same files. Repeating work on unchanged inputs wastes time; treating a proposed change as a deployed result is equally misleading. Prooflane provides a portable, read-only planning and evidence layer you can use with your own workflow.

- **Component compiler:** resolve transitive dependencies, group jobs by a deterministic bundle fingerprint, and verify declared files once per distinct path per pass. Each job keeps its own identity.
- **Component discovery:** find declared capabilities, interfaces, supported inputs, test references and exact dependency closures; index local Python declarations without uploading source.
- **Release compatibility:** compare both application orders using declared before/after hashes and unchanged dependencies. Shared writes, changed pins and file/directory conflicts become visible.
- **Release preflight:** compare actual file bytes against a manifest before or after a release. A separate declared review must name the exact normalized manifest fingerprint.
- **Work-cycle evidence:** interpret explicit START, HEARTBEAT and END events, reject malformed or future events, and label stale activity as unknown rather than idle.
- **Scope selection:** select unclaimed work only where inventory is explicitly complete; exclude installed, active and held IDs.
- **Exact evidence lookup:** match a complete declared input identity, rehash pinned input and artifact files, and expose stale, ambiguous, negative and failed review states. Shared fixture startups are only planning candidates under an exact reset declaration.
- **Incremental impact:** compute reverse dependency closure across before/after catalogs, identify affected jobs, and reuse immutable JSON values through a bounded in-memory cache keyed by the same exact evidence identity.
- **Numeric contract fixtures:** generate deterministic integer and rational boundary/negative cases from explicit ranges, inclusivity, exclusions and units; keep each case's input fingerprint.
- **Paired stage timings:** record actual repeated samples with exact workload, source, environment, suite and output identities; reject non-comparable pairs.
- **Storage audit:** rank explicitly scoped local files, report exact duplicate candidates and hardlink accounting, and compare caller-declared closed SQLite snapshots without modifying or deleting them.
- **Asset map:** read explicit HTML entrypoints, local CSS/JS references, exact byte pins and observed script order; label lexical JavaScript imports as unverified.

## Quick start

Python 3.10+; no runtime dependencies. From a checkout:

```sh
python -m examples.demo
python -m examples.education
python -m examples.math_core
python -m examples.lesson_compiler
python -m unittest discover -s tests -v
python -m prooflane --help
python -m examples.ci_integration
python -m examples.evidence_reuse
python -m examples.incremental
python -m examples.benchmarks
python -m examples.storage
```

The general generated demo groups 1,000 distinct synthetic jobs into one compatible component bundle, verifies the component bytes, reports a dependency conflict in one release order, and selects eligible work. This is a functional example, not a measured production speedup or adoption claim.

Optionally install the checkout with `python -m pip install .`.

The published JSON Schemas live in [`schemas/`](schemas/). They help external tooling validate the shape of catalog, jobs, release manifests and work events. Prooflane's runtime checks remain authoritative for cross-field rules, graph cycles, safe paths and exact local bytes. `jsonschema` is optional and used by schema tests in CI; the library itself has no runtime dependencies.

## Commands

| Command | Input | Result |
| --- | --- | --- |
| `compile catalog.json jobs.json --root checkout` | Component DAG, recipes, job specifications | Bundles, job fingerprints, pin status |
| `discover catalog.json query.json --root checkout` | Declared capability query and optional local bytes | Candidate declarations, closure and pin status |
| `symbols paths.json --root checkout` | Explicit list of local Python paths | AST symbol names, kinds and line references |
| `compare release-a.json release-b.json` | Two release manifests | Compatibility in both directions |
| `preflight release-a.json --root checkout --phase before --gate review.json` | Manifest, local files, optional review declaration | Exact byte matches, declared gate match |
| `work events.json --now 2027-01-01T10:10:00Z` | Explicit work-cycle event records | Reported activity and stale/unknown state |
| `scope plan.json inventory.json` | Group-to-ID map and complete inventory | Eligible, installed, active, held and unknown IDs |
| `evidence identity.json records.json --root checkout` | Exact identity and evidence records | Read-only reuse candidate or reason it is invalid |
| `fixtures jobs.json` | Per-ID fixture jobs and reset declarations | Possible shared startup groups |
| `impact before.json after.json jobs.json --root checkout` | Before/after catalogs, jobs, optional current bytes | Affected and unchanged job IDs |
| `boundaries contract.json` | Explicit numeric field contracts | Valid and invalid boundary cases with exact fingerprints |
| `benchmark before.json after.json` | Two stage timing records | Comparable p50/p95 summaries or mismatch reasons |
| `storage scope.json --root checkout` | Explicit file paths and optional protected/active labels | Sizes, duplicate candidates and unsupported metadata |
| `snapshots pair.json --root checkout` | Two closed SQLite paths and exact hashes | Schema, integrity and row-preservation findings |
| `assets entrypoints.json --root checkout` | Explicit public HTML entrypoints | Local asset references, missing files, duplicate references and byte-derived version status |

Prefix each command with `python -m prooflane`.

See [exact evidence reuse](docs/evidence-reuse.md) for the contract and a runnable synthetic example. A matching record never suppresses a test or authenticates a reviewer.

See [incremental impact and cache](docs/incremental.md) for read-only invalidation and bounded in-memory result reuse.
See [numeric boundary fixtures](docs/numeric-contracts.md) for exact arithmetic, fixture planning and the limits of projected cases.

See [benchmark evidence](docs/benchmarks.md) for comparable stage measurements and the raw synthetic CI artifact.

### Component catalog (schema 1)

```json
{
  "schema_version": 1,
  "components": [
    {"id": "core", "pins": {"core.txt": "REPLACE_WITH_LOWERCASE_SHA256"}},
    {"id": "renderer", "depends_on": ["core"]}
  ],
  "recipes": {"render": ["renderer"]}
}
```

Jobs are a JSON array, for example `[{"id":"job-1","recipe":"render","params":{"size":4}}]`. A bundle fingerprint describes the dependency closure, not the job-specific parameters. The separate job fingerprint includes the complete job specification. A candidate key is returned only when declared file pins match in both read passes. Omitting `--root` means verification is unknown.

### Release manifest (schema 1)

```json
{
  "schema_version": 1,
  "task_id": "update-renderer",
  "author": "builder",
  "ids": ["job-1"],
  "files": {
    "renderer.txt": {
      "before": null,
      "after": "REPLACE_WITH_LOWERCASE_SHA256"
    }
  },
  "dependencies": {
    "core.txt": "REPLACE_WITH_LOWERCASE_SHA256"
  }
}
```

Replace the placeholder values with hashes of exact bytes. A null before/after hash explicitly means an absent file. Dependency pins must describe unchanged files. Preflight reports the normalized manifest SHA; a review JSON object contains `task_id`, `reviewer`, `verdict` (PASS) and `manifest_sha`. A provided mismatching gate or mismatching bytes gives exit code 2.

### Work events and scope

```json
[
  {"agent":"builder","run_id":"run-1","task_id":"task-1","event":"START","at":"2027-01-01T10:00:00Z"},
  {"agent":"builder","run_id":"run-1","task_id":"task-1","event":"HEARTBEAT","at":"2027-01-01T10:05:00Z"},
  {"agent":"builder","run_id":"run-1","task_id":"task-1","event":"END","outcome":"DONE","at":"2027-01-01T10:12:00Z"}
]
```

For scope selection, use a plan such as `{"render":["job-1","job-2"]}` and inventory `{"complete_groups":["render"],"installed":["job-1"]}`. Unlisted groups are incomplete by default.

## Limitations and safe use

Prooflane never writes to the checkout, deploys, executes jobs, deletes files, contacts a service, or authorizes releases. SHA-256 detects byte differences, not semantic compatibility. Repeated reads catch ordinary drift, not adversarial concurrent file mutation; use an immutable checkout or OS-enforced isolation when needed. Paths are deliberately restricted to a portable subset and file symlinks/reparse points are rejected. Declared reviews and activity records are not authenticated; integrate actual independent review, trusted event sources, tests, and an external release lock in your own process. Silence is not evidence of idleness. No production data is included.

## Maintenance

This is an initial public release. The next steps are to improve the schemas, add adapters for public CI providers, and collect reproducible external use cases. Issues with minimal synthetic reproductions and test-backed contributions are welcome.

MIT licensed. The repository is intentionally standalone; examples are synthetic.
