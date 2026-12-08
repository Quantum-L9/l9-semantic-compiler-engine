# DEP-C — compiler-owned Dependency realization seam

Campaign `sce-realization-fidelity-w4`, lane DEP-C (CTO ASSIGN, operator directive D11). Lane repo:
Quantum-L9/l9-semantic-compiler-engine, base fresh origin/main. Branch:
campaign/sce-realization-fidelity-w4-depc. Objective: prove the compiler can realize an ordinary
Dependency without Node realization. Required conformance stays intact.

This file carries the brief's SPEC and NON-GOALS verbatim.

## SPEC
- docs/evidence/dep-c/LANE-SPEC.md. Your first commit writes this SPEC and the NON-GOALS into it, verbatim.
- passes/binding_selection.py becomes kind-aware. It stops hardcoding `technology: python` and `transport_technology: gate-sdk` for every kind (:22-23). It selects among catalog target bindings whose `applies_to.product_kind` equals the product's kind; target technology and transport come from the binding, never from a constant. For `node` the selection is unchanged: python-gate-node@1 resolves exactly as today, proven by the existing tests plus a regression test. For `dependency` against the admitted catalog @95015fcb, which has no such binding, it refuses with a typed UNRESOLVED_REFERENCE that names the kind, the catalog revision and .github#305. It never falls back to a Node binding.
- birth-closure becomes kind-aware. The Node stage (compile_node) runs only for `node`. For a non-Node kind the closure never invokes node-build, never requires Gate transport, and never emits constellation identity. If final conformance is required, it is still built in full or refused; it is never omitted. With no admitted binding for the kind, the closure refuses at the binding stage with the typed refusal above, not at a node stage.
- Tests, red first:
  1. node closure and selection are byte-identical to before, on existing fixtures;
  2. dependency selection against the admitted catalog gives the typed refusal;
  3. a dependency closure never calls compile_node;
  4. a TEST-ONLY catalog fixture with a clearly labelled synthetic `dependency` binding drives the dependency path through lowering and the closure, with no node stage. The fixture is named `synthetic_*`, is never used by the CLI or by any real compile, and carries a comment citing .github#305 as pending admission;
  5. a dependency that declares Gate actions is refused.
- Register the tests in Repo.mk repo-test-fast and keep the guard green. Run targeted tests and ruff. The full suite belongs to CI; report it as "full suite NOT RUN (gate)".
- ADR: add an additive note to docs/adr/0007-birth-closure.md, and a CHANGELOG entry.

## NON-GOALS
- No admitted or real dependency binding.
- No edits to .github, l9-repo-template or l9-conformance.
- No change to node behavior.
- No weakening of required conformance.
- No Memory writes.
- No artificial declarations in any committed product input.
