# ADR-0020: Generated behavior for Dependency packages, behind the same gate

## Status

Proposed. Source: campaign SCE-BEHAVIORAL-REALIZATION-01, lane C6, 2026-12-23. The semantics it
implements are a Foundation candidate (`l9.schema/implementation-ir@3`,
`l9.binding/python-dependency-package@2`, with `l9.schema/behavior-contract@1` and
`l9.binding/python-behavior@1` of [ADR-0019](0019-generated-behavior-for-gate-nodes.md)). Nothing here is
admitted. One decision changes the default path: decision 1.

## Context

- `l9.implementation-ir/v2` lists a dependency's public surfaces and has no field that says what realizes one.
  `v3` adds one optional field, `behavior_contract_ref`, and the rules that go with it.
- `python-dependency-package@1` binds product code and generates none. It lowers `v2` and stays as admitted.
- A name in `build.target_binding_refs` that the pinned catalog does not hold was ignored, and the implied
  binding was used. A product that asked for `@2` without the gate would have been built under `@1`.

## Decision

1. **A named binding that the lock does not hold is refused. This changes the default path** of
   `implementation-build`, `node-build`, `package-build` and `birth-closure`. The refusal is
   `TARGET_BINDING_MISSING` with `field: build.target_binding_refs`. It is given beside an explicit
   `--target-binding` too, because the option chooses a binding and does not withdraw the name. A lock older
   than v3.55.0, which holds no dependency binding, keeps its frozen `admitted_since` refusal: that one comes
   first.
2. **`@2` is selected only by name**: in the topology, or by `--target-binding`. A product that names nothing,
   or `@1`, gets `@1`. Naming both is refused.
3. **The binding's own rules choose the ImplementationIR.** Under the gate of ADR-0019 a binding that declares
   `v3` is lowered with the schema read at the candidate revision, and every one of its rules has a check. A
   binding that consumes the admitted `v2` is refused under the gate: it generates nothing there.
4. **A surface is one callable.** Each generable surface is its own behavior module and is exported from the
   import package by its id. An id that is no identifier, or that another member already has, is refused. A
   surface without a contract is emitted exactly as under `@1`, so one product may mix both.
5. **The consumer supplies the ports.** A surface that calls an outbound port takes the port objects as a
   parameter. The package names each bound adapter of that port, says when its class cannot answer the call, and
   constructs none. There is no composition root, entrypoint, transport or registration.
6. **Generated modules need Python 3.10.** A `requires_python` that admits an older one is refused.
7. **The closure reads the authority the package was built under.** The admitted lock does not hold `@2`, so
   the rules that `birth-closure` states in the documents come from the candidate. A binding without rules is
   refused and never written as an empty list. The closure contract and the suite binding do not change.
8. **The label travels** in the Stage 14 receipt, the package manifest and receipt, and the birth
   requirements. No birth-ready claim is made under the gate.

## Consequences

- Every output of a product that names a binding its lock holds, or none, is byte-identical (evidence in the
  lane record). `test_cli_dependency_refusal_shape_is_frozen` is unchanged.
- **The tests of `v3` are not hermetic yet.** The schema is not carried in this repository, because a copy needs
  the operator's approval. They read it from a Foundation object store named by
  `L9_CANDIDATE_AUTHORITY_ROOT`. Without that variable 46 tests skip: 43 of 54 in
  `test_generated_behavior_dependency.py` and 3 of 9 in `test_generated_behavior_closure.py`.
- A workflow `pass_body` residual is not discharged by a behavior contract. The two describe different
  operations, and nothing in the semantics says when one realizes the other.
- `conformance/closure.json` has no field for the pending-admission label, so the runner cannot see it and
  reports `birth_passable: true` for a candidate build. The label is in the requirements and the package.

## Open questions

| Question | Owner |
|---|---|
| Should the closure contract carry the pending-admission label, so that no gate reads a candidate as birth-passable? | l9-conformance |
| Should `local-call/v2` call a generated function directly? It passes one mapping and reads one, while a generated callable takes keywords, may be awaited and returns an `Outcome`. The witness uses product-owned wrappers | l9-conformance |
| When, if ever, does a behavior contract realize a workflow pass body? | Quantum-L9/.github |
