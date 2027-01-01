# Component discovery

Extend a catalog v1 component with `version`, `interface`, `capabilities`, `supported_inputs`, and `tests`. `id`, `depends_on`, and `pins` retain their existing meaning. All fields are explicit declarations; Prooflane cannot infer compatibility from a matching name.

For example, `{"capability":"solve","input":"integer"}` is a query JSON. Run `python -m prooflane discover catalog.json query.json --root checkout`. The response lists each candidate's exact dependency closure and file pins. `ELIGIBLE_DECLARATION` requires a complete declaration and matching local bytes. `STALE_PIN`, `INCOMPLETE`, `UNSUPPORTED_INPUT`, and `AMBIGUOUS` keep uncertainty visible. This does not execute tests or constitute independent acceptance. A missing root leaves local bytes unverified.

For source navigation, pass a JSON list such as `["lib/solver.py"]` to `python -m prooflane symbols paths.json --root checkout`. Python AST declarations include qualified names and 1-based line references. Missing, unreadable and parse-error files are reported separately. Duplicate names remain separate rows by qualified name and line. The index is lexical, not a resolved call graph. JavaScript indexing is not claimed. Source is read locally and never sent to a service.
