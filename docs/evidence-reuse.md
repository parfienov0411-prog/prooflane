# Exact evidence candidates and fixture startups

Run the public example from a checkout:

```sh
python -m pip install .
python -m examples.evidence_reuse
python -m unittest discover -s tests -v
```

The JSON should report `CANDIDATE_REUSE` for matching declarations and bytes, `STALE` after a declared dependency fingerprint changes, `BLOCKED_BY_NEGATIVE` when a matching HOLD exists, and `ARTIFACT_INVALID` after the report file changes. Two synthetic jobs produce one proposed startup group because their complete identities and reset declaration match. No tests are skipped.

The `evidence` CLI accepts an identity JSON object, an array of evidence records, and `--root` for local input and artifact files. The `fixtures` CLI accepts an array of per-ID jobs. [Versioned schemas](../schemas/) describe these inputs: `evidence-identity-v1`, `evidence-records-v1`, and `fixture-jobs-v1`. Record and fixture schemas refer to the identity schema; offline validators should register the three local schemas by `$id` before validating.

An identity has `schema_version: 1`, SHA-256 fields `source_sha`, `manifest_sha`, `dependency_sha`, `suite_sha`, `harness_sha`, `fixture_sha`, `environment_sha`, nonempty `scope_ids`, and nonempty `input_pins` mapping portable relative paths to exact byte SHA-256. The seven SHA fields are supplied by the adopter and must describe the full source, manifest, dependency closure, suite, harness, fixture and environment, respectively. Prooflane rehashes local `input_pins` twice. When a non-file condition changes, the caller must produce a new identity; Prooflane cannot inspect arbitrary external services or environments.

Each record has a stable `id`, the full identity, a `verdict` of PASS/HOLD/BLOCK/FAIL, a declared review with reviewer and verdict, and at least one pinned artifact path. Matching HOLD/BLOCK/FAIL blocks reuse even if another record says PASS. Multiple matching PASS records are ambiguous. A non-PASS review prevents candidacy. Artifact bytes are rehashed twice and mismatches make the record invalid. A matching review declaration is not authenticated independent approval. File bytes do not prove semantic compatibility, test execution or deployment.

For startup planning, each fixture job retains its own ID and identity. A shared group requires the same complete identity and the same declared reset protocol SHA. Omit `reset` for a fresh startup. The declaration is not proof that reset actually isolates state; the adopter must execute and verify reset, run each ID's assertions, and use a fresh environment when isolation is unknown. The output is a plan, not a scheduler.

The example is synthetic. It measures no time or memory savings. Reusing an evidence candidate in an actual process requires independently trusted provenance, current release locks and the adopter's own acceptance rules.
