# Author a portable interactive lesson

Prooflane's lesson starter joins a declared math operation with pinned components and a small public interaction contract. It runs without a web app, database, network or private curriculum. The [synthetic example](../examples/lesson_compiler.py) compiles fraction, proportion and linear-equation recipes and plays each through inspect, wrong answer, undo/redo and correction:

```sh
python -m pip install . jsonschema
python -m examples.lesson_compiler
python -m unittest discover -s tests -v
```

To author a new recipe, start with the [lesson recipe schema](../schemas/lesson-recipe-v1.schema.json) and a Prooflane component catalog. The recipe identifies an authored statement and its UTF-8 SHA-256, one [`prooflane.math`](math-core.md) operation, a catalog recipe, a renderer component, numeric objects that refer to operation arguments, ordered inspect actions and a final answer action. Each inspect action declares which objects become visible. The final action supplies a diagnostic and hint for wrong attempts. The supported validation contract is `prooflane.math.verify.v1` with `exact_or_status` answers.

Call `compile_lesson(recipe, catalog, root)`. The compiler verifies the source text hash, resolves the existing catalog DAG and checks all component file pins. It rejects missing or stale components and an unpinned renderer. It returns a deterministic `plan_sha`, stable authored `task_id`, public presentation contract and **private** operation/expected result. Store the private section on your trusted host; send only `LessonSession(plan).view()` to a client. A changed renderer pin changes the plan fingerprint while the authored task ID remains the same.

For JSON files, the equivalent author-time command is `python -m prooflane.lesson_cli recipe.json catalog.json --root checkout`. Its stdout contains the private validation section and should be handled as an author artifact, not returned directly to a learner.

`LessonSession` is an in-memory reference protocol. `advance()` reveals declared numeric objects one step at a time. `submit(answer)` calls the math verifier, retains a wrong attempt and shows its diagnostic and hint; a later equivalent exact answer can complete the lesson. `undo()` and `redo()` replay the local attempt log. The optional `prooflane.renderers.text.render(view)` demonstrates a frontend adapter and consumes only the session view. A production frontend can implement the same contract with its own UI and persistence.

This starter supports direct numeric argument references and one final exact answer action. It has no authorization, durable event store, independent mathematical proof, geometry drawing or automatic source provenance verification beyond supplied text bytes and component pins. The authored statement, hints and renderer belong to the adopter; the public example uses new synthetic text. Compiling a plan never installs a release or claims learner outcomes.
