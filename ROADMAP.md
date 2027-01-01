# Roadmap

Prooflane is an early, standalone open-source toolkit. The following are planned milestones, not claims about existing adoption or delivery dates. We will prioritize based on real user feedback and reproducible cases.

## 0.1 — available

- Deterministic bundle planning and file pins.
- Exact before/after release preflight and directional conflict detection.
- Explicit work-cycle evidence and safe scope selection.
- Standalone education case study and unit tests on synthetic data.

## 0.2 — make it easier for real projects to adopt

- [ ] Versioned JSON Schemas and validated example fixtures.
- [ ] GitHub Actions example that consumes actual change manifests and exports machine-readable evidence.
- [ ] Document a minimal integration without exposing private project files or credentials.
- [ ] Reproducible benchmarks separating planning overhead, file hashing and execution.
- [ ] External maintainer feedback and independent issue reproductions.

## 0.3 — stronger review and interoperability

- [ ] Trusted provenance for independently recorded review decisions.
- [ ] Adapter interfaces for external release locks and evidence stores.
- [ ] Invalidated-scope reports identifying exactly which dependent jobs need reconsideration.
- [ ] Optional local summary of reuse, eligible work, conflicts and observed releases.

## Long-term vision

A small interoperable standard for evidence-driven component delivery, so that a new capability can be reused across many work items rather than rebuilt repeatedly. Educational platforms are a motivating use case; the interfaces should remain general enough for other shared-component software projects.

Success will be demonstrated with runnable integrations, real issues/PRs, reproducible measurements and actual users who choose to report their experiences. We will not treat synthetic jobs as deployed lessons or self-reported activity as verified production output.
