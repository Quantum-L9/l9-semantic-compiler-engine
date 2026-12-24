# ADR-0012: Authority pin at Semantic Foundation v3.62.0 and the admitted ImplementationIR v2 route

## Status

Proposed. Source: operator ruling, campaign COG-SEMANTIC-REBIRTH-01, compiler train stage A,
2026-12-22 (decision D1).

Numbering: ADR-0011 (typed operating rules, #227) is the last accepted number on `main`, so this
is 0012.

## Context

- The compiler implements canonical meaning at exactly one `Quantum-L9/.github` revision
  (`product/compiler.py` `_CANONICAL_AUTHORITY_REVISION`). Until this change that was `88f6f96c`
  (Semantic Foundation v3.55.0).
- CONSTELLATION-ADVANCE held the pin there. MC-A252 (the stale-pin rule) and MC-A276 (option b)
  ruled that the pin stays and that dependency realization stays blocked and recorded
  (`docs/campaigns/CONSTELLATION-ADVANCE/SCE.md` SCE-12,
  `docs/campaigns/CONSTELLATION-ADVANCE/evidence/SCE-11-authority-convergence.md`).
- A `dependency` product bound to `l9.binding/python-dependency-package@1` cannot be realized at
  v3.55.0. The binding emits no composition root because the consumer owns the process lifecycle.
  Both ImplementationIR contracts at `88f6f96c` allow a root only `generable`, `bound` or
  `unresolved`, so every dependency IR carried an unresolved composition root
  (`.github` ADR-046, "Known semantic gap admitted unresolved").
- Semantic Foundation v3.58.0 closes the gap. `l9.schema/implementation-ir@2` gains the
  composition-root disposition `consumer_owned`, valid only for a binding that declares the
  consumer-lifecycle rule (`.github` #305 option A, ADR-050).
- The engine refuses every revision but its pin (`REVISION_MISMATCH`). Its candidate gate
  `l9.semantic-compiler.gate/implementation-ir-v2-pending-foundation-admission@1` refuses any
  candidate revision whose `technology_capabilities.yaml` differs from the pinned bytes, and that
  catalog changed in v3.56.0. So no route reached `consumer_owned` without moving the pin.

## Decision

### 1. The pin moves to `218057b03a76f7af51cf51f5cc647831b1de772e` (v3.62.0)

- The operator approved moving the pin to an admitted revision at or after v3.58.0. **This overrides
  MC-A252 and MC-A276 for campaign COG-SEMANTIC-REBIRTH-01 only.** Both rulings stand for every
  other campaign: a pin move is still its own decision, never a side effect.
- v3.62.0 is the latest release whose packet carries an owner decision.
  `docs/semantic-foundation/v3.62.0/admission-decision.json` records `decision: admit`, candidate
  `d16b0a6f`, owner record issue comment 7878942677.
- `218057b0` is `.github` main at #434, the merge that carries that packet. Its `semantics/` tree
  is `1643885e`, the tree of the admitted candidate. `.github`'s own
  `docs/semantic-foundation/admission-evidence/v3.62.0.json` names the same merge commit.
- v3.62.1 has no decision packet and v3.63.0 has no release record. Neither is used.
- `.github` main after `218057b0` changes one `semantics/` file, `repository_registry.yaml`
  (commit `8121950`). That commit is a registration, not a release, so the pin stays on the
  admission merge.

### 2. What the move changes

| Catalog | At `88f6f96c` | At `218057b0` | Change |
| --- | --- | --- | --- |
| `technology_capabilities.yaml` | `153ae7e7` | `00b60a1c` | technology id `gate-sdk` renamed `gate-sdk-transport` (`.github` `5a86419`, F-M161) |
| `binding_catalog.yaml` | `454e3187` | `3db89eda` | `python-gate-node@1` names the renamed id; `l9.binding/validation/local-sat-law-ir@1` added |
| `implementation_ir_v2.schema.yaml` | not pinned | `61588fa8` | pinned for the first time |

- The other nine pinned catalogs keep their bytes.
- `88f6f96c` becomes a historical replay. Its bytes of the two changed catalogs are preserved under
  `authority/replay/88f6f96c/`. `575ed15e`, `95015fcb` and `acbd296b` keep their `575ed15e`
  binding catalog and take the `88f6f96c` technology catalog, which is byte-identical at all four
  revisions.
- No replay revision resolves the v2 contract (`_REPLAY_UNPINNED_CATALOGS`). A replay keeps the
  output it had when its revision was current.
- `passes/python_node.py` lowers for the renamed transport id. It still accepts the old id, which
  only a replay binding catalog can name, because every catalog is byte-pinned per revision.
- The Stage 14 and Stage 15 receipts name the catalog coordinates of the authority's own revision.
  Before, a replay receipt named the current pin's coordinates.

### 3. ImplementationIR v2 is on the admitted route, chosen by the binding's own rule

- A target binding that declares
  `consumes_only_l9_implementation_ir_v2_lowered_from_a_manifest_satisfying_the_resolved_manifest_gate`
  is lowered from the pinned `l9.schema/implementation-ir@2`. Every other binding is lowered from
  `@1`. Nothing names a product, a product kind or a binding id.
- At `218057b0` exactly one binding declares it: `l9.binding/python-dependency-package@1`.
  `l9.binding/python-gate-node@1` does not, so **Node products stay on v1**. The Foundation
  requires nothing else.
- The v2 contract is a derived-lock source only for a product kind that has such a binding. A Node
  lock keeps the sources it had (seven without a kind exception); a dependency lock gains the
  v2 contract as an eighth.
- A lock at the current pin that omits the v2 contract is refused for such a binding. It is never
  downgraded to v1.
- Admitted v2 output carries no pending-admission label. Stage 15 still accepts only v1.

### 4. The pending-admission gate is re-scoped, not removed

`…/implementation-ir-v2-pending-foundation-admission@1` stays the only way to read a v2 contract
and binding catalog from a revision the compiler does not pin. Its output is still labelled
pending admission, and no admitted consumer reads it. This follows the membership-closure gate,
which also outlived the admission of its subject.

### 5. A port serving a declared public surface is required (v2 only)

- Defect: `required_ports` counted adapters and inbound actions only. A dependency whose public
  contract is a programmatic surface routes no action to its port, so the port was optional. An
  optional port is never bound and never a realization blocker. Under v2 such a product had zero
  blockers and would have been accepted with its only public port unrealized.
- Fix: under v2, an inbound port whose `contract_refs` carry a declared surface's `contract_ref`
  is required. It is then `bound` when its `implementation_ref` names existing code, and an
  unresolved realization blocker otherwise.
- A declared surface that no inbound port serves is refused with `UNRESOLVED_REFERENCE`, naming
  the surface. The binding's rule `unresolved_contract_port_adapter_or_implementation_ref_fails_closed`
  requires it, and an interface action with no inbound port is refused before lowering too. The IR
  has no disposition field on a surface, so it could not carry this as an unresolved obligation.
- Ports are counted per surface entry, never by surface id. A repeated id is refused with
  `AMBIGUOUS_SEMANTICS`, and an entry value that is not a reference with `UNSATISFIED_PRECONDITION`.
- The correspondence is the one `implementation_ir_v2.schema.yaml#witness.item_shape` records. No
  field is added to the IR.
- v1 has no surface field and is unchanged.

### 6. A missing or malformed lock is a typed refusal

`implementation-build` with `--authority-root` and no lock file died with `FileNotFoundError`. It
now refuses with `UNSATISFIED_PRECONDITION`, in the shape every other missing declaration input
uses. Every stage reads the lock through the same loader. A lock that is not one YAML mapping, or
whose `authority`, `current_global_sources` or source entry is not a mapping, is `INVALID_SPEC`.
With `--authority-root`, `product-build` still leaves the manifest unresolved for such a lock.

## Not decided here

- **`birth-closure` still lowers a non-node product from v1** (closed by
  [ADR-0014](0014-dependency-conformance-closure.md)). Its refusal shape is the frozen
  factory interface of CTO DIRECTIVE DEP-C
  (`tests/test_dependency_realization_seam.py::test_cli_dependency_refusal_shape_is_frozen`).
  Moving it to the binding-declared contract removes the `…#composition_root` refusal from that
  shape. That needs an operator ruling. `compile_implementation(binding_declared_ir=…)` is the one
  switch.
- **The binding's declared `selection` block is still evaluated on the candidate route only.** If
  the admitted route evaluated it, every dependency would stay `unresolved`: the block declares
  `distribution_form` unknown and carries `gate_exposure` as an unresolved realization on every
  outcome. The admitted v2 receipt (`verification_basis.binding_selection`) and the
  `implementation-build` output (`binding_selection`) therefore state `not_evaluated`: `realizable`
  and `pass` do not claim that the binding is compatible with the product.
- **The reading of the required-port rule.** The canonical rule is
  `a_port_is_required_unless_the_manifest_declares_no_adapter_and_no_inbound_action_for_it`. The
  compiler reads it as naming when a port may be optional, not as forbidding a required port in
  that case. Whether the Foundation states the surface case itself is the Foundation's to decide.
- **The release.** `CHANGELOG.md` for 0.23.0 says the pin move ships as 0.24.0. The version, the
  CHANGELOG section and the release notes belong to that release change.
- The lock mode stays `assumed_admitted_bundle`. The two workflow bindings are still not admitted
  (`.github` #323).

## Consequences

- Every artifact that records the authority revision changes: derived locks, ProductManifests,
  ImplementationIRs, receipts, node manifests and conformance closures. A consumer pinned to
  `88f6f96c` must re-lock.
- A Node ImplementationIR names `transport_technology: gate-sdk-transport`. One generated node
  source file changes, `composition.py`, and only where it records provenance: the header lines
  naming the ImplementationIR digest and the authority revision, and `IMPLEMENTATION_IR_DIGEST`.
- A dependency compiled with `implementation-build` no longer reports `…#composition_root` as a
  blocker. A port that serves a public surface and names no code now is one.
- The pending-admission pass `obligation_binding_satisfaction` matches obligation tokens verbatim.
  The pattern role `gate_sdk` no longer matches the renamed transport id, so those two obligations
  of a Node read `UNRESOLVED` instead of `DECLARED`. The pass is unchanged.

## Evidence

- `src/l9_semantic_compiler/product/compiler.py` (pins, replay tables, `implementation_authority`,
  `compile_implementation`, `refuse_pending_admission`); `passes/implementation.py`
  (`binding_consumes_ir_v2`, `surface_routes`, `required_ports`, `unserved_public_surfaces`); `passes/python_node.py`;
  `engine/solver_profile.py`; `cli.py`
- `semantics.lock.yaml`; `authority/admitted/.github/`; `authority/replay/88f6f96c/`
- `tests/test_authority_pin_move_v3_62.py`; `tests/test_authority_pin_move_v3_55.py` (now the
  replay); `tests/test_composition_root_consumer_lifecycle.py`;
  `tests/test_sce_gdr_e1_missing_input.py`
- `docs/evidence/authority-pin-v3.62.0/PIN-MOVE.md`: the catalog census, every re-baselined value
  and its field-diff proof
