# From one reusable component to hundreds of learning activities

## Motivation and public/private boundary

Prooflane was developed in response to a concrete engineering challenge: coordinating parallel development of an interactive mathematics learning platform. The product vision is an international online learning service where independent tutors can prepare personalized lessons, teach through a shared visual board, and use game-inspired mathematical scenarios with clear learning objectives.

A single mathematical mechanism can support many activities. A common presentation or interaction improvement should reach every compatible activity without rebuilding each one manually. At the same time, changing a shared mathematical contract must invalidate stale approvals rather than silently breaking dependent work.

That challenge is not unique to education. Any team delivering multiple features or products from shared components faces the same planning, dependency, and verification problems. Prooflane makes those generic mechanisms available under MIT.

The educational application, curriculum, lesson bank, student records, operational history, and private infrastructure are **not included**. This document describes motivation and ambitions, not a publicly deployed education product or measured learning outcomes.

## Reproduce the sample

```sh
python -m examples.education
python -m unittest discover -s tests -v
```

The example generates 1,200 independent task specifications: 400 fractions, 400 proportional relations, and 400 linear equations. It checks each result using exact rational arithmetic and plans them using three compatible component bundles. Every task retains a distinct ID and job fingerprint.

| Measured output of the synthetic example | Result |
| --- | ---: |
| Generated task specifications | 1,200 |
| Exact arithmetic checks passed | 1,200 |
| Compatible bundles | 3 |
| Unique pinned contract files | 5 |
| Observed file-hash reads in planning | 10 |
| Target IDs for a single shared presentation change | 1,200 |
| New IDs created by that presentation change | 0 |

All data is generated in a temporary directory. These counts describe the example, not existing students, production lessons, real external contributors, or a measured speedup.

## Release scenario

1. **Plan:** a shared mathematical contract, presentation settings and family-specific operation contracts define the dependency graph.
2. **Select work:** the explicit inventory excludes an installed ID, an active ID, and a held ID. The remaining 1,197 are eligible in this complete sample inventory.
3. **Verify:** the candidate changes only one presentation file. A simulated review declaration names the exact manifest fingerprint; preflight verifies the before bytes.
4. **Coordinate:** a competing contract change is incompatible if applied first. The presentation change may precede it according to these declared bytes. Prooflane reports the two orders separately.
5. **Observe:** the sample changes the temporary presentation file and verifies the after bytes. Changing the shared contract then causes preflight to fail. The old review declaration cannot make mismatching files pass.

The sample is deliberately small in scope: it does not render real lessons, authenticate reviews, or perform a production deployment. A future integration needs independent pedagogical and technical review, verified source content, a release lock, and privacy-preserving evidence.

## What we hope to build in the open

Reusable components for teams developing software with multiple human and AI contributors, a stable exchange format for evidence, CI adapters, and reproducible examples that can run in local or open-source education projects. See [the roadmap](../ROADMAP.md). Contributions and independent evaluations are welcome.
