# P2: computed membership closure (spec)

**Scope**
- Campaign: `scu-2026-12`, workstream P (projection resilience), lane P2. Brief kind: builder.
- Inputs:
  - P1 census, PR #114: `docs/campaigns/scu-2026-12/P1-membership-dependency-census.md`, including the F114-1 correction.
  - P0 witness, PR #115: `tests/test_scu_p0_auditor_admission_witness.py`.
  - CTO ANSWER relaying the Foundation census, `Quantum-L9/.github#310` @4ea1fed, F0-3 and F0-6 items 1-2.
- Governing projection: `l9.projection/coding-agent-execution@1`, bundle `@acbd296b0714`. It applies `l9.contract/authority-boundary@1` and `l9.contract/monotonic-subordination@1`.
- Invariants this lane must respect:
  - L9-MONOTONIC-001: no NORMATIVE constraint is weakened.
  - L9-PROMOTION-001: pending admission grants nothing.
  - L9-UNKNOWN-001: an unresolvable reference fails closed.

## The operation

Closure is **one named selector operation**: `reference_closure` in the candidate successor `l9.selector-model/global@2`, from Foundation lane F1 at `Quantum-L9/.github#312` @`31e848d`. That candidate is not admitted.

| Item | Candidate name (`src/l9_semantic_compiler/passes/projection.py`) |
|---|---|
| Operation id | `MEMBERSHIP_CLOSURE_OPERATION = "reference_closure"` |
| Selector token | `MEMBERSHIP_CLOSURE_SELECTOR = "$.invariants[?(@.id in $sources.contracts[*].source_invariants)]"` |

A profile uses the operation by listing the token among its `invariants` selectors. For such a profile:

```
roots       = every contract record the profile's `contracts` selectors select
              (exact id, whole `$.contracts`, `[*]` wildcard or filter alike; F114-1)
I_required  = ∪ canonical(root).source_invariants  for root in roots   (exactly one hop)
I_explicit  = the ids the profile's other `invariants` selectors select (possibly none)
I_effective = I_explicit ∪ I_required
```

- **One hop.**
  - There is no transitive walk and no `governed_by` traversal.
  - The edge is not re-applied to a member that happens to carry it.
  - There is no contract → contract edge.
- **Mechanism.** Each required id that is not already selected becomes one exact-id selector, appended after the explicit selectors.
  - The result is a selection of the canonical source, kept in canonical ledger order, and selection equivalence re-proves it on verify.
  - The pure function is `close_membership(roots_document, roots_selectors, target_document, explicit_selectors)`.
- **Fail closed.**
  - A cited id absent from the ledger is a missing selector result (`InvalidProfile`).
  - A non-string or non-identifier citation is refused, because closure cannot be decided.
  - The token anywhere but once among the `invariants` selectors is refused.
  - A profile using the operation without a `contracts` source is refused.
  - A request that projects the target class without the root class is refused (`InvalidRequest`).
- **Single copy.** This is the check the `.github` validator runs as RC-017, RC-028, RC-037 and DOMAIN-006: every selected contract's `source_invariants` are selected, fail closed on non-string entries, in ledger order. The compiler held no copy of that loop before P2 (searched `src/` and `tools/`), so this function is its only copy here. `tests/` contains only P0's independent witness assertion.
- **Receipt.**
  - The target artifact's receipt keeps every existing criterion: `selection_equivalence`, `source_currentness`, `projection_digest`, `payload_schema`, `forbidden`, and the rest.
  - It adds `membership_closure`, carrying the operation, the root source (ref, digest, selected root ids), the edge, and every member as `{id, provenance}`. Provenance is `explicit` or `required_by:<first selected root citing it>`.
  - The root source is added to the receipt `inputs`.

## Opt-in: a successor profile, pending admission

- **Form.** A successor projection-profile entry (`@n+1`) whose `invariants` selectors use the operation.
  - It is not a field, and the admitted `@n` is never edited.
  - The CTO's first candidates are `auditor-execution@2` and `strategic-planner-value@2`.
- **Gate.** Until the operation is admitted, a profile using it is refused (`UnknownSemanticOperator`, with `operation`, `selector` and `pending_admission` diagnostics) unless the caller is inside `pending_admission_membership_closure()`.
  - That is a context-local switch. No CLI path or request field sets it; only tests and fixtures enter it.
- **Candidate pin.** `MEMBERSHIP_CLOSURE_CANDIDATE` binds the names to the two F1 candidate files by revision `31e848d` and sha256, with status `candidate_pending_admission`. The files are vendored byte-exact under `tests/fixtures/scu_2026_12/p2/candidate/`. The pin is carried into every closure receipt criterion. Admission is the operator's batch decision.

## Acceptance criteria

| # | Criterion | Test (`tests/test_scu_p2_computed_closure.py`) |
|---|---|---|
| C1 | One hop over every selected contract root. A second hop is not pulled in, whether through the ledger or through an edge carried by a member. Roots include whole-collection selections. | `test_closure_does_not_follow_a_second_hop[False/True]`, `test_whole_collection_contract_selection_supplies_every_root` |
| C2 | Every admitted profile the compiler compiles today produces byte-identical artifacts, digests and receipts, or the identical typed failure. That is every projection (58) and composition (29) profile at `Quantum-L9/.github@95015fcb`, 74 of which compile. Compared against a baseline captured from compiler `main` `08e7f34`, which reproduced byte-identically across two independent runs. | `test_every_admitted_profile_compiles_byte_identically` |
| C3 | Receipts still carry selector equivalence, source currentness and projection digest, and list each closure member with its provenance. | `test_receipt_keeps_its_criteria_and_names_every_member_with_provenance` |
| C4 | The auditor-admission subject needs zero manual membership edits. The operation over `contracts-conformance@1`'s own selectors equals the admitted hand-edited `contracts-conformance@2` selection byte for byte. `auditor-execution@2` (= @1 + the operation) compiles end to end. | `test_closure_reproduces_the_admitted_hand_edited_auditor_successor`, `test_auditor_execution_successor_compiles_through_the_operation`, `test_without_closure_the_auditor_subject_has_the_recorded_gap` |
| C5 | Over all 35 admitted profiles with both classes, the operation reproduces every closed selection exactly. It reports exactly two as not closed: `strategic-planner-value@1` {L9-DERIVED-001} and `contracts-conformance@1` {L9-AUDIT-001}. | `test_operation_reproduces_every_closed_admitted_selection_exactly`, `test_operation_reports_strategic_planner_value_as_not_closed` |
| C6 | No admitted schema's `enum`/`const`/`min_items` is deleted or relaxed. `strategic-planner-value@2` adds L9-DERIVED-001, and the unchanged v1 enum refuses it (P1 Q1). | `test_closure_does_not_relax_an_admitted_schema_enum` |
| C7 | Reachable only through the pending-admission switch, and no admitted profile uses the operation. | `test_operation_is_refused_outside_the_pending_admission_switch`, `test_operation_outside_the_invariants_selectors_is_refused`, `test_no_admitted_profile_uses_the_operation` |
| C8 | Determinism and fail-closed edges. | `test_closure_output_is_deterministic`, `test_a_cited_invariant_absent_from_the_ledger_fails_closed`, `test_a_non_string_citation_fails_closed`, `test_a_closure_target_is_never_projected_without_its_root_source` |

## Fixture

`tests/fixtures/scu_2026_12/p2/`:
- `semantics.tar.gz`: the exact `semantics/` tree of `Quantum-L9/.github@95015fcb`, the revision the compiler admits (`product/compiler.py` `_CANONICAL_AUTHORITY_REVISION`).
- `FIXTURE.yaml`: provenance, digests and the closure census.
- `baseline.json`: the byte-identity baseline.
- `compile_all.py`: the shared compile-everything helper.

The archive is committed into a temporary repository with a fixed identity and fixed dates, so the authority revision, and every receipt, is reproducible.

## P0 witness

- **Approach.** The P0 witness projects the admitted `contracts-conformance@1` through the default path. Under C7 that path does not close, so its strict xfail stays correct until a `.github` successor profile uses the admitted operation. C4 proves the same closure on the same subject.
- **Open question.** The brief names P2 as the trigger for removing the xfail marker; that conflict is with the CTO as a CTO-QUESTION.
- **Schema dependency.** `contracts-conformance@1` binds a dispatch payload schema to its own exact ref. An opt-in successor of it therefore needs its own registered schema at the Foundation.

## Non-goals

- No `.github` record is written. These are CTO-QUESTIONs:
  - the admitted operation id and field (F1);
  - a projection-engine pipeline step, if wanted (P1 Q2);
  - the `strategic-planner-value` schema decision (P1 Q1).
- No schema is edited.
- No transitive closure.
- No LawIR, new node, or pattern work.
