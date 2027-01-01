# A ten-minute release check

This example works on Python 3.10+ and uses only public synthetic text files. Prooflane has no runtime dependencies. From a checkout:

```sh
python -m pip install .
python -m examples.ci_integration > prooflane-evidence.json
python -m unittest discover -s tests -v
```

Open `prooflane-evidence.json`. `accepted_example` should be `true`. `compiled` reports two jobs sharing one verified component bundle. `ordering.forward` allows release A before B. `stale_ordering.forward` reports `NEXT_DEPENDENCY_CHANGED`, and `preflight.stale_before.bytes_match` is `false`. The script copies the fixture to a temporary directory, applies each synthetic update there, and checks its before and after bytes. It never writes to the real checkout. The `review-*.json` files are *declared* independent reviews for demonstration only; they are not authenticated.

To inspect individual CLI results, start with the unchanged fixture:

```sh
python -m prooflane compile examples/ci_project/catalog.json examples/ci_project/jobs.json --root examples/ci_project
python -m prooflane compare examples/ci_project/release-a.json examples/ci_project/release-b.json
python -m prooflane compare examples/ci_project/release-a.json examples/ci_project/release-stale.json
python -m prooflane preflight examples/ci_project/release-a.json --root examples/ci_project --phase before --gate examples/ci_project/review-a.json
```

To adopt this in another repository, create your own catalog and job list with stable IDs. Pin every file in the dependency closure to its SHA-256 of exact bytes. For each proposed update, declare `before` and `after` hashes for changed files, plus hashes for unchanged dependencies. Compare candidate manifests in both orders. Run preflight on an immutable checkout before applying a change and again on the resulting checkout. Record the JSON output as CI evidence. Use your own trusted review and release lock; Prooflane's gate JSON checks a declaration, not a person's identity.

The [CI workflow](../.github/workflows/tests.yml) runs on Windows and Linux with Python 3.10 and 3.12. It installs optional `jsonschema` for schema tests and uploads `prooflane-evidence.json` as a build artifact. The fixture hashes and declared manifest fingerprints can be regenerated with `python -m examples.build_ci_fixture` after intentionally changing its text files; tests catch accidental drift.

## Schema and runtime contract

`schemas/catalog-v1.schema.json`, `jobs-v1.schema.json`, `manifest-v1.schema.json` and `work-events-v1.schema.json` use JSON Schema Draft 2020-12. The CLI accepts the same version-1 JSON formats and rejects duplicate JSON keys. `jobs` may carry extra job-specific fields and those fields participate in the job fingerprint.

JSON Schema checks local shape, types and basic patterns. The Python runtime additionally checks duplicate component/job IDs, unknown recipes and dependencies, graph cycles, conflicting pins, case-insensitive path collisions, Windows reserved path parts, file/directory conflicts, changed bytes and manifest gate fingerprints. It also checks event order and time against a caller-supplied clock. Schema validation alone is insufficient for those rules. The schema path pattern is intentionally a first filter; runtime `relative_path` is authoritative. The `date-time` format requires a format-aware schema validator, and the runtime requires an explicit timezone offset.

The report is reproducible for this fixture, not a speedup or a claim that any update was deployed. `NO_DECLARED_CONFLICT` means only that the declared hashes do not conflict. Actual tests, independent review, provenance and deployment verification belong to the adopter's release process.
