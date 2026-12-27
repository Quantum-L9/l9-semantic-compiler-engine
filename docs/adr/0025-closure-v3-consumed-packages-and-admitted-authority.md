# ADR-0025: Closure v3: the compiled package, what it consumes, and an admitted authority

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-27. The form is l9-conformance ADR-003
section 2, released in l9-conformance v0.4.0 (`b42553e4`). This does items 1 to 3 of that release's compiler
handoff (`docs/campaigns/CONF-COMPOSED-PRODUCT-01/COMPILER-HANDOFF.md`). It succeeds the closure version of
[ADR-0014](0014-dependency-conformance-closure.md) and completes [ADR-0023](0023-compiled-packages-as-inputs.md).

## Context

- The closure bound product source and never said which compiled package the source belongs to, or which other
  package it was built against. A script in l9-conformance rearranged the compiler's output to say it.
- Every closure stated `candidate_not_admitted`, although the compiler reads only bytes the owner admitted. No
  receipt could rest on an admitted authority.

## Decision

1. **A dependency's closure is `l9.conformance-closure/v3`.** To v2 it adds `subject.archetype_ref`,
   `package {dir, manifest_digest}` and `consumed_packages`. The node closure (v1) is unchanged.
2. **`birth-closure` takes `--consumed-package`**, resolved exactly as `package-build` resolves it. The closure repeats
   the records of the package's own manifest, verbatim and in order, with `dir`, and carries each tree under
   `consumed/<n>/`.
3. **What the runner would refuse is refused here, with its reason:**

   | Code | Case |
   |---|---|
   | `consumed_package_needs_another_package` | a consumed package was compiled against a package this product does not consume under the same record |
   | `consumed_package_is_also_product_source` | the product ships under the import name of a package it consumes |
   | `product_source_shadows_a_compiled_module` | a product file is imported under a compiled module's name |
   | `consumed_package_not_expressible` | the product gets no closure that has a field for one, or no closure at all |

   Output that would hold a consumed package, or be written into one, is refused before anything is cleared.
   A required capability that no given package provides is not refused: the command reports it with
   `provided_by: null`, as `package-build` does (ADR-0023, point 5), and the closure names no package for it.

4. **`authority_status: admitted` is stated only for an admitted build.** All of these must hold: the lock's verified
   bytes are at the release `resources/conformance/ADMITTED_RELEASE.yaml` records, no candidate was read, and the
   schema digests are that release's. The record is `l9.binding/conformance-closure@3`; it adds no bytes. A test holds
   it equal to the authority pin. The compiler admits nothing: the runner checks the claim against its own record.
5. **The closure's authority revision comes from the lock's bytes** and not from its label, as the package's does.

Two builds keep an older statement, because v0.4.0 cannot judge the newer one:

- **A build under a pending-admission gate stays on v2.** v3 binds a package whose target binding is admitted, and
  its binding is not. Such a build takes no `--consumed-package`.
- **A closure over `l9.fixture-ir/v2` stays `candidate_not_admitted`.** The release admits the schema, but the
  runner's receipt check wants `l9.fixture-ir/v1` in every admitted closure (`l9_conformance/receipt.py`,
  `SCHEMA_REFS`) and stops without a receipt. This is a defect for l9-conformance.

## Evidence

- `tests/test_dependency_closure_runner.py` runs with l9-conformance v0.4.0: a composed product passes with the package
  it was built against, another valid build of that package in its place is refused, and so is a changed schema digest.
- Advertising-Bot's core (l9-wip `7b5f265b`), compiled and judged with no builder: 124 of 124 cases pass and the
  receipt records `admitted: true` with v3.64.0. It is not birth-passable: no profile with an obligation is bound.

## Consequences

- **A consumer of v2 must read v3 before it moves to this compiler.** Known: l9-repo-template
  (`scripts/birth-runner/birth_conformance.py`) maps `dependency` to v2 and receipt `@3`; it needs v3 and receipt `@4`.
  It pins its compiler, so nothing changes for it until that pin moves.
- **A consumed package runs only what its compiled tree holds.** A provider whose surface is bound to product source
  names that source in its manifest and does not carry it, so a case that reaches it is an `error`.
- Moving the authority pin needs the release record moved with it. Until l9-conformance records the new release, its
  runner refuses the claim.
- Not done here: a profile's status from the `.github` ledger, a `local-witness/v1` index, and a closure for a Service.
