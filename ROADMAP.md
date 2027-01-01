# Roadmap

Prooflane is an early, standalone open-source toolkit. The following are planned milestones, not claims about existing adoption or delivery dates. We will prioritize based on real user feedback and reproducible cases.

## 0.1 — available

- Deterministic bundle planning and file pins.
- Exact before/after release preflight and directional conflict detection.
- Explicit work-cycle evidence and safe scope selection.
- Standalone education case study and unit tests on synthetic data.

## 0.2 — make it easier for real projects to adopt

- [x] Versioned input JSON Schemas and validated synthetic fixtures.
- [x] GitHub Actions example that consumes exact change manifests and exports machine-readable synthetic evidence.
- [x] Document a minimal read-only integration without private project files or credentials.
- [ ] Reproducible benchmarks separating planning overhead, file hashing and execution.
- [ ] External maintainer feedback and independent issue reproductions.

## 0.3 — stronger review and interoperability

- [ ] Trusted provenance for independently recorded review decisions.
- [ ] Adapter interfaces for external release locks and evidence stores.
- [ ] Invalidated-scope reports identifying exactly which dependent jobs need reconsideration.
- [ ] Optional local summary of reuse, eligible work, conflicts and observed releases.

## Engineering work packages

The issue tracker is the implementation queue. These are independent, reviewable workstreams, not completed features. Follow their dependencies; keep common schemas, fingerprints and validation logic reusable across releases.

| Workstream | Issue | Priority |
| --- | --- | --- |
| Versioned schemas and runnable CI integration | [#1](https://github.com/parfienov0411-prog/prooflane/issues/1) | Foundation |
| Exact evidence validity and isolated fixture planning | [#2](https://github.com/parfienov0411-prog/prooflane/issues/2) | High |
| Capability discovery and source symbol map | [#3](https://github.com/parfienov0411-prog/prooflane/issues/3) | High |
| Incremental impact analysis and immutable component cache | [#4](https://github.com/parfienov0411-prog/prooflane/issues/4) | High |
| Deterministic contract boundary fixtures | [#5](https://github.com/parfienov0411-prog/prooflane/issues/5) | High |
| Comparable measurements and stage benchmarks | [#6](https://github.com/parfienov0411-prog/prooflane/issues/6) | High |
| Read-only storage/snapshot audit | [#7](https://github.com/parfienov0411-prog/prooflane/issues/7) | Optional adapter |
| Static asset map and bounded public-asset cache | [#8](https://github.com/parfienov0411-prog/prooflane/issues/8) | Optional adapter |

**Delivery discipline:** complete the adoption foundation and publish small, verified releases as independently useful workstreams become ready. Build compatible work in parallel only when interfaces and ownership are clear. Keep the core read-only: optional caches and adapters must make side effects explicit, never delete data or make authorizing decisions. Test using standalone, generated examples; external integrations must provide their own privacy-preserving source evidence. Report synthetic outcomes and actual measurements separately. No production, usage or adoption claims without supporting evidence.

## Long-term vision

A small interoperable standard for evidence-driven component delivery, so that a new capability can be reused across many work items rather than rebuilt repeatedly. Educational platforms are a motivating use case; the interfaces should remain general enough for other shared-component software projects.

Success will be demonstrated with runnable integrations, real issues/PRs, reproducible measurements and actual users who choose to report their experiences. We will not treat synthetic jobs as deployed lessons or self-reported activity as verified production output.
