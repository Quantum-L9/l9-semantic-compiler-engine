# 04. Compiler-local invariant, placed at its real product owner

The operator-approved intent is: **A birth-ready generated node is not complete merely because a `node.whl` exists. The compiled result must be accompanied by semantically grounded executable tests, fixture vectors, verified driver bindings, coverage, provenance and reproducible evidence.**

At baseline, ProductTopology `requirements.hard_constraints` carries the compiler's local build obligations; its `requirements.invariant_refs` references 28 upstream semantic invariants and must not acquire an invented `SC-029` identifier. `repository-spec.yaml` delegates product meaning to ProductTopology. Therefore place two precise, complementary *compiler-local candidate hard constraints* in `product-topology.yaml`, without creating a new global owner or modifying `.github`:

**HC-BIRTH-CLOSURE-COMPLETE.** For every node with `conformance.final_conformance_required: true` and a claimed strict birth-ready build, the compiler MUST emit a coherent, version- and digest-bound compiled closure containing the installable node package, all source-determined FixtureIR and ConformanceIR, executable test suite, fixture vectors, exact driver binding and per-law static coverage. A missing or stale required component MUST refuse the strict build claim. The compiler MUST NOT require a future execution receipt to produce this closure.

**HC-BIRTH-EVIDENCE-STATE.** A compiled or rendered test MUST NOT be represented as executed, conformance-passing or admitted without evidence from its independent executor on the exact compiled closure. When execution occurs, the resulting verified receipt, per-law coverage and falsification/measurement evidence MUST bind to the immutable compiled closure. A test expectation MUST derive from source law/contract, never from implementation output.

These are **candidate authored constraints** for compiler implementation, not admitted global semantic law. Existing partial `node-build` behavior and products for which conformance is legitimately not required remain unchanged.

**Verification:** both clauses in `requirements.hard_constraints`, no change to 28 `requirements.invariant_refs`, no invented global `SC-*` token, negative tests for structural incompleteness, false execution claim, omitted/stale receipt and runtime/build dependency cycle.
