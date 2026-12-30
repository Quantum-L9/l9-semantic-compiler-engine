# ADR-0034: A product declares its witness suite

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-30. Closes SCE-FPR-B23.

## Context

- l9-conformance runs a `local-witness/v1` suite: the product's own witness modules and an index that names a module, a
  registry and the cases (its ADR-003). A product with ports needs one, because a table of plain calls gives no ports.
- Nothing let a product say which module that is. ADR-0032 left it open instead of guessing.

## Decision

1. **The product names its suite** in its RepositorySpec: `repository_structure.conformance_witnesses: <module>:<registry>`,
   the form of `conformance_driver`. This compiler reads the field. The Foundation does not define it, and a later release
   may adopt it.
2. **The fixture document says what each witness proves.** A `witnesses` entry with `id` and `cites`, and neither `input` nor
   `expected`, is the registry's witness of that id. No new document exists.
3. **The module lies directly in one declared conformance harness root**, and that whole root is the suite. Every file is
   bound by digest and must be exactly the one the named commit holds.
4. **The registry is read from the source and never run.** Read are the mapping it is assigned, `registry["name"] = ...`, and
   functions decorated by a function of the module that stores its argument there. A name registered in another way is not
   seen, so a law that cites it is refused.
5. **Anything that does not resolve is refused by name**: the declaration, the root, the module, the registry, an empty
   registry, a repeated or unknown witness, a law that is not declared, a changed file, and a file that would be loaded in
   place of the runner's or a package's.
6. **A product may declare cases, witnesses or both.** One closure has one suite, so beside witnesses the cases do not run.
   Each is listed as unresolved with that reason, and a law such a case cites stays open. It is never reported as passed.
7. **A witness is never evidence about a provider.** The index says `reference_ports`, the only value the runner accepts.

## The gap in the Foundation

`l9.schema/fixture-ir` states a case as calls with declared expectations. A witness is code, so it is no fixture case, and
`l9.schema/conformance-ir` wants every witness to be one. The compiler checks every other rule with the witnesses in the
place of cases, emits a fixture IR that holds no invented case, and records `fixture_ir_states_no_composed_witness` in the
birth requirements. This is the second departure of a closure without a driver, after the one of ADR-0014.

## Consequences

- The runner executes the witnesses of a synthetic composed service and reports one that does not hold as failed
  (`tests/test_witness_suite.py`).
- A product that declares no suite gets the closure it had: a synthetic dependency and service, built before and after,
  do not differ in one of 64 files.
- A registered witness no law cites is bound and does not run. The birth requirements name it.
- A Node and a build under a pending binding cannot declare a suite; both are refused.
- Running cases and witnesses in one closure needs a change in l9-conformance.
- Advertising-Bot's service has to declare its suite, state its laws in a fixture document and keep what its witnesses import
  in one harness root.
