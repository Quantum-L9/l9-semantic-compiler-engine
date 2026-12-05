# A3 — Pattern-to-port-obligation derivation: specification

Campaign `scu-2026-12`, lane A3, builder. This spec restates the CTO's lane brief as acceptance
criteria and records the lane-local implementation decisions. It adds no criterion of its own.

Inputs: the A0 census (PR #112, `docs/campaigns/scu-2026-12/A0-pattern-realization-census.md`) and
the A5 comparative witness census (PR #113, `docs/campaigns/scu-2026-12/A5-comparative-witness-census.md`).

## Pinned authority

| Input | Coordinate |
|---|---|
| Authority revision | `Quantum-L9/.github` `95015fcb19fa5125073d38b1f706088676853598` (admitted v3.47.0, the compiler's `_CANONICAL_AUTHORITY_REVISION`). Both blobs below are identical at `.github` `main` `7ed3ac5`. |
| `semantics/architecture_patterns.yaml` | `l9.architecture-patterns/global@1`, blob `34514b74f464b52133ce2d58c33416a9bf967c5d`, raw sha256 `c4adbeff6e953404aaafe275a13a387e9fdd0d9bd8dbe3adfa46af88cfe2a323`, semantic digest `sha256:47d50782aeddef1e30584f9b6985113a29cdb3f291ae50349571f16751c71952` |
| `semantics/derivation_profiles.yaml` | `l9.derivation-profiles/global@1`, blob `7f35ecfbdd921bbf817bfa325e6ad4f04c3bac15`, raw sha256 `98c3d74473f099d68d777e0934d4fb8eab9b8daebc69b873a2273aafea0f169b`, semantic digest `sha256:0872e140194dc3d54f55ea3e8a2bbc53d4156be03a0ff7dec12338128afc0655` |
| Pinned copies | `authority/admitted/.github/architecture_patterns.yaml` and `authority/admitted/.github/derivation_profiles.yaml`, byte-exact from `95015fcb`. That is the revision every other `.github` pin in `semantics.lock.yaml` is bound at, so the lock stays coherent at one revision (`_lock_source_revision`). Each lock entry records `sha256`, and the loader verifies it alongside blob sha and semantic digest. |
| Profile | `l9.derivation/pattern-to-port-obligations@1`: `architecture_pattern` → `port_obligation`, operators `structural_requirement`, `capability_requirement`, `forbidden_surface`; requires `admitted_pattern`, `selected_pattern_identity`; produces `port_obligation_ir` |

## Acceptance criteria

1. **Pin.** `semantics.lock.yaml` pins `architecture_patterns.yaml` and `derivation_profiles.yaml` at
   the named `.github` revision, with blob sha and semantic digest. The test records the raw sha256.
   A selected pattern id the pinned catalog does not admit is refused with `UNRESOLVED_REFERENCE`,
   `requirement: admitted_pattern`.
2. **Coverage.** For `runnable-node@1`, `semantic-core-gate-adapter@1`, `dependency-package@1` and
   `semantic-core-provider-adapter@1`, in that order, a test derives obligations under all three
   operators. Every obligation carries a trace that resolves, by JSON pointer, to the declared item
   of the pinned pattern record.
3. **Unmet ARCH-PATTERN-004/006.** For a pattern lacking `preconditions` or `forbidden`, a test
   asserts that the derived applicability or `forbidden_surface` is `UNRESOLVED`, not empty or passed.
4. **Witnesses.** The State witness (`tests/specimens/l9-state-354a177`) and the Cog declared
   candidate pass through the same code path. An AST test asserts the module names no pattern,
   product or witness. The Cog real-repository case, which has no selection, refuses on
   `selected_pattern_identity`.
5. **Gate.** `port_obligation_ir` is produced only behind
   `l9.semantic-compiler.gate/port-obligation-ir-pending-foundation-admission@1`, carries
   `admission.status: pending_admission`, and the lane produces no `l9.port-ir/v1` record.
6. **No regression.** Existing tests and receipts are unchanged. The targeted tests and CI pass
   (required check `Analyze (central Core)`). The new test module is in `Repo.mk` `repo-test-fast`.

## Decisions (lane-local)

- **Operator-to-field mapping** (A5 §1.1). Only these uniform fields are consumed, by field name:
  - `structural_requirement` reads `structure.nodes` (roles), `structure.edges` (`from`-`relation`->`to`)
    and `structure.layers`.
  - `capability_requirement` reads `guarantees` and `architecture_obligations`.
  - `forbidden_surface` reads `forbidden`.
  - `preconditions` is the applicability input. Preconditions are reported per item as `UNRESOLVED`
    (`no_canonical_binding_to_a_product_topology_slot`), never evaluated or passed.
- **Not consumed.** The descriptive fields that the catalog's `semantic_compiler` projection
  excludes (`id`, `class`, `purpose`, `common_examples`, `examples`, `compatible_with`) are never
  consumed. Every other record field (for example `atomic_unit`, `rules`, `invariant`, `lifecycle`,
  `runtime_identity`, `admission_rule`) is reported as `non_uniform_field_not_consumed`. That list
  is computed from the record's keys; it is not a per-pattern table.
- **Absence.** An absent `forbidden` makes `forbidden_surface` `UNRESOLVED`, and an absent
  `preconditions` makes applicability `UNRESOLVED`. An absent optional field, such as `structure` or
  `architecture_obligations`, yields `NONE_DECLARED` for that operator. A malformed item is reported
  `item_not_in_uniform_shape`, and nothing is reconciled.
- **Selection** is the explicit `--selection`, else the topology's
  `architecture.required_pattern_refs`, else a refusal. Optional and recommended refs are never a
  selection, and nothing is inferred from code or topology shape. A selection is sorted, so
  permutations give byte-identical output (A5 M3).
- **Roles stay unbound.** Role and edge obligations carry `topology_binding: UNBOUND`. No canonical
  record binds a pattern role to a ProductTopology slot (A5 P5, Q2).
- **Subject** is an opaque coordinate. `obligation_digest` excludes it, so identical selections over
  different subjects give identical obligations (A5 M1, M2).
- **Separate pin table.** The two catalogs are pinned in `passes/pattern_port_obligations.py`
  (`PATTERN_DERIVATION_CATALOG_PINS`) and verified with the same rule as `_pinned_catalog`: lock
  coordinates, bytes, semantic digest, artifact id, `canonical: true`. They are not added to
  `_CANONICAL_CATALOG_PINS`, so derived product locks and their receipts are unchanged.
- **Wiring.** The new command `l9-semantic-compiler pattern-port-obligations` is the only pipeline
  entry. `compile_product`, its gates and its receipts are untouched.

## Out of scope

Evaluating preconditions against topology, binding roles to topology slots, interpreting non-uniform
fields, registering `port_obligation_ir` in `ir_catalog.yaml`, and any `.github` change. The first
three wait on canonical successors (A5 Q2–Q4); the IR registration is a pending Foundation candidate.
