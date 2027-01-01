# Paired stage timing evidence

Run `python -m examples.benchmarks > raw.json` from a clean checkout. The script measures seven actual repetitions in two passes for component planning, exact cache lookup and fixture planning on synthetic inputs. CI preserves `prooflane-benchmarks.json` as a raw artifact. These timings depend on the machine and current load; they are not published as a universal speedup.

Each benchmark record pins its stage, cold/warm category, workload, source files, environment, suite, output and candidate. `python -m prooflane benchmark before.json after.json` reports p50 (median) and nearest-rank p95 only when stage, category, workload, source, environment, suite and output match. Candidate identity may differ when comparing implementations. Missing or non-finite samples are rejected. A changed output or workload returns `NOT_COMPARABLE`.

The example compares two passes of the same implementation to demonstrate reproducibility and format validation. It does not compare the full development workflow or claim a time saving. For a meaningful before/after change, keep the same exact workload and independently establish equivalent outputs, then collect repeated samples under controlled conditions.
