# 11 | Compatibility, versioning, migration and refusal semantics

## Preserve existing public behaviors

- `node-build` without `--birth-ready`: partial outputs and typed Unknowns remain useful; no global mandatory suite rule is forced onto exploration.
- `node-build --birth-ready`: existing strict readiness and birth-closure equality remain, extended only by verified minimum test-completeness conditions.
- `birth-closure`: optional conformance when a product legitimately declares it not required; preserve `conformance_not_required` path.
- `product-build`: retains canonical stage 8/12 IDs and recorded statuses; changes that supply generated fixtures still use current IR validation and lossless provenance.
- `pytest/v2`: retained as exact target binding; no invented `pytest/v3` until a material representation counterexample demonstrates insufficiency and its owner admits a successor.
- `l9.conformance-closure/v1`: preserve exact parser-compatible existing fields. Additional diagnostics need existing extension space or a distinct compiler-local optional sidecar rather than silently changing a closed schema.
- Source-authored fixture cases and source-owned harness implementations are never rewritten to fit generated cases.
- Old compiled closures retain historical digests; accepted newer closures are successors, not mutations of history.

## Authority compatibility

Global v3.40.0 fixture/conformance schemas remain candidate. The compiler's candidate binding is allowed to prove a candidate-mode rehearsal but not report final admitted conformance. The agent should inspect `.github` exact current status before choosing an authority version, and if upstream admission is required, route it as a separate operator decision.

## Product schema compatibility

- Existing product topologies without fixture cases must not cause an exception in exploratory compilation.
- A product declaring conformance required but missing necessary fixtures/driver must receive a typed *birth-ready* refusal; never a green compiled closure with missing components.
- A product with product-authored fixtures should get identical observable behavior and case identities when no derivation is enabled/eligible (unless a separately admitted change explicitly supersedes this).
- For schema+law forms the compiler can derive, add generated cases deterministically with stable IDs and no duplicate/conflicting authored case.
- Product-specific request formats such as Content-to-Record's domain YAML must not be silently rewritten as JSON Schema; derive target constraints only from exact verified semantics or return a typed gap.

## Error and Unknown distinctions

Use existing typed error taxonomy where applicable (`UNRESOLVED_REFERENCE`, `REVISION_MISMATCH`, `INVALID_SPEC`, `TARGET_BINDING_MISSING`, `LOWERING_UNAVAILABLE`, `SEMANTIC_DIVERGENCE`). Do not create new global error enums from this pack. When existing errors are insufficient, route an owner-specific contract change.

- **Refusal:** Known invalid source, missing required binding, contradictory law, unsupported operator or schema mismatch at current required stage.
- **Unknown:** Future or externally owned evidence not available; preserved in obligations and coverage with stage semantics.
- **No safe derivation:** A law exists but does not determine a complete executable witness. Coverage records this, and only the law's actual verification class and lifecycle requirement decide whether birth-ready is blocked.
- **Execution failure:** Runner detected incorrect behavior; independent result, not a compile-time property.
- **Not executed:** Generated tests exist but are not yet run; cannot report pass or conformance completion.

## Version and release handling

If the current schema cannot express a necessary, source-backed operator, propose the minimal successor at `.github` with a structural falsifier. Do not reinterpret `l9.fixture-ir/v1` fields locally. The compiler can retain a local experimental candidate behind appropriate label if already allowed, but cannot call it admitted.

## Migration order

1. Pin old and new behavior with regression fixtures.
2. Land source-level product constraint and minimal validator in the same reviewed change where possible, so there is no period of ungoverned promise.
3. Integrate Stage 8/12 with existing lowering, without modifying the command ABI.
4. Add law-derivation operators incrementally with exact generic tests.
5. Add derived coverage view and closure byte verification only if the existing closure is insufficient.
6. Prove independent runner compatibility and negative-falsifier suite.
7. Publish PRs via verified governance process; do not merge/deploy under this pack.

## v1.2.0 contract preservation

Ordinary partial builds remain backward-compatible; strict Phase A closure cannot depend on a future runner receipt. `passes/birth_ready.py` remains a structural proof. The independently verified Phase B birth gate is an additional downstream qualification, never a redefinition of existing conformance or authority. Keep exact coordinate resolution unchanged.
