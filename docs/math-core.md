# Prooflane Math: exact arithmetic starter module

`prooflane.math` is a standalone optional import within the `prooflane-toolkit` distribution. It needs Python 3.10+ and no external runtime dependencies. The code and synthetic examples are newly written for this public repository.

```sh
python -m pip install .
python -m examples.math_core
python -m prooflane.math generate-linear 42
python -m unittest discover -s tests -v
```

The public API is `evaluate(spec)`, `verify(spec, submitted)`, `rational(value)` and `generate_linear(seed)`. A spec is a versioned JSON object with `schema_version: 1`, `operation` and `args`. The [operation schema](../schemas/math-operation-v1.schema.json) validates shape; runtime checks domains, units, bit limits and operation-specific rules. No input is executed as a Python or symbolic expression.

For example, `{"schema_version":1,"operation":"linear.solve","args":{"a":"2","b":"3","c":"8"}}` represents `2x + 3 = 8`. `evaluate` returns status `UNIQUE` and exact value `5/2`. `verify(spec, "10/4")` returns `{"correct":true,"reason":"MATCH"}`. The verifier does not return the expected value. A renderer or lesson host decides when to reveal `evaluate`'s result.

Supported operations are `fraction.add`, `.subtract`, `.multiply`, `.divide`; `quantity.add` for equal unit labels; `proportion.solve` for `a/b = x/d`; `linear.solve` for `a*x+b=c`; `linear.system2` for two equations in x and y; and `statistics.mean` and `.median`. Linear equations and systems report `UNIQUE`, `NONE` or `INFINITE`. Other operations report `VALUE`. All finite values are canonical rational strings with a unit label, where `1` means dimensionless. Answers for a non-dimensionless result must include both `value` and `unit`.

Rational inputs accept integers, exact strings such as `-3/4` or `0.125`, or numerator/denominator objects. Floats, booleans, formulas, zero denominators and numbers beyond 256 numerator or denominator bits are rejected. Statistics accept 1–1000 values. Unit labels are explicit strings; this starter module checks equality for addition but does not implement dimensional conversion or compound unit algebra. Invalid specs raise `DomainError`; malformed submitted answers return a failed verdict.

The CLI accepts JSON files: `python -m prooflane.math solve task.json` and `python -m prooflane.math verify task.json answer.json`. The generator emits a deterministic synthetic linear equation for a nonnegative 64-bit integer seed. Tests include equivalent rational answers, wrong answers, invalid denominators, exact decimal parsing, singular systems and independent equation residual checks for 100 seeds. This starter is not a symbolic solver or a claim of full mathematical coverage.
