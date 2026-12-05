# P2: computed membership closure (spec)

**Scope**
- Campaign: `scu-2026-12`, workstream P (projection resilience), lane P2. Brief kind: builder.
- Inputs:
  - P1 census, PR #114: [`P1-membership-dependency-census.md`](P1-membership-dependency-census.md).
  - P0 witness, PR #115: `tests/test_scu_p0_auditor_admission_witness.py` and `tests/fixtures/scu_2026_12/auditor_admission/`.
- Governing projection: `l9.projection/coding-agent-execution@1`, bundle `@acbd296b0714`. It applies `l9.contract/authority-boundary@1` and `l9.contract/monotonic-subordination@1`.
- Invariants this lane must respect:
  - L9-MONOTONIC-001: no NORMATIVE constraint is weakened.
  - L9-PROMOTION-001: the opt-in grants no admission.
  - L9-UNKNOWN-001: a missing cited invariant fails closed, never defaults.

## What P2 computes

Inside the existing selector and projection machinery, for a profile that opts in:

```
roots       = the contract records the profile's own `contracts` selectors select
I_required  = ∪ canonical(root).source_invariants  for root in roots   (one edge, in root order)
I_explicit  = the ids the profile's own `invariants` selectors select
I_effective = I_explicit ∪ I_required
```

- **Bounded.** Only the explicitly selected contract roots are used, and only their `source_invariants` edge is followed.
  - Nothing a member references is followed: there is no invariant → contract → invariant hop.
  - The same edge is not re-applied to a member that happens to carry it.
  - There is no contract → contract edge.
- **Mechanism.** Each required id that is not already selected becomes one exact-id selector, `$.invariants[?(@.id=="…")]`, appended to the profile's declared selectors.
  - The result is still a selection of the canonical source, so selection equivalence re-proves it on verify.
  - Members keep canonical ledger order (`select_records` preserves source order).
- **Fail closed.**
  - A cited id that is absent from the ledger is a missing selector result (`InvalidProfile`).
  - A reference that is not an exact identifier is refused.
  - A request that projects the target class without the root class is refused (`InvalidRequest`), because the target's bytes depend on the root source.
- **Receipt.**
  - The target artifact's receipt keeps every existing criterion: `selection_equivalence`, `source_currentness`, `projection_digest`, `payload_schema`, and the rest.
  - It adds `membership_closure`, carrying the protocol, the root source (ref, digest, selected roots), the edge, and every member as `{id, provenance}`. Provenance is `explicit` or `required_by:<first selected root citing it>`.
  - The root source is added to the receipt `inputs`.

## Opt-in: pending admission

- **Field.** `membership_closure: {protocol: l9.membership-closure/contract-source-invariants@1}`.
  - The name and protocol are this compiler's placeholder until the Foundation candidate defines them. They change to that candidate's terms when the master relays it.
- **Gate.** A profile carrying the field is refused (`UnknownSemanticOperator`, with a `pending_admission` diagnostic) unless the caller is inside `pending_admission_membership_closure()`.
  - That is a context-local switch. No CLI path or request field sets it; only tests and fixtures enter it.
  - Any other protocol value is refused, even inside the switch.
- **Admitted profiles.** No admitted profile declares the field, so admitted output is unchanged.

## Acceptance criteria

| # | Criterion | Test (`tests/test_scu_p2_computed_closure.py`) |
|---|---|---|
| C1 | Closure computes `I_effective = I_explicit ∪ I_required`, limited to selected roots and one edge. A second hop is not pulled in, whether reached through the ledger or through an edge carried by a member. | `test_closure_does_not_follow_a_second_hop[False/True]` |
| C2 | Every admitted profile the compiler compiles today (every projection and composition profile in the admitted tree at `Quantum-L9/.github@95015fcb`) produces byte-identical artifacts, digests and receipts, or the identical typed failure. Compared against a baseline captured from compiler `main` `08e7f34`. | `test_every_admitted_profile_compiles_byte_identically` |
| C3 | Receipts still carry selector equivalence, source currentness and projection digest, and list each closure member with its provenance. | `test_receipt_keeps_its_criteria_and_names_every_member_with_provenance` |
| C4 | The auditor-admission subject compiles with zero manual membership edits under the opt-in. The closed `contracts-conformance@1` selection equals the admitted hand-edited `contracts-conformance@2` selection byte for byte. `L9-AUDIT-001` is `required_by:l9.contract/independent-audit@1`. | `test_without_closure_the_auditor_subject_has_the_recorded_gap`, `test_closure_admits_the_auditor_subject_with_zero_membership_edits` |
| C5 | No admitted schema's `enum`/`const`/`min_items` is deleted or relaxed. Closure over `strategic-planner-value@1` adds `L9-DERIVED-001`, and its unchanged v1 enum refuses the projection (P1 Q1). | `test_closure_does_not_relax_an_admitted_schema_enum` |
| C6 | Closure is reachable only through the pending-admission opt-in, and no admitted profile enables it. | `test_opt_in_is_refused_outside_the_pending_admission_switch`, `test_opt_in_with_another_protocol_is_refused`, `test_no_admitted_profile_declares_the_opt_in` |
| C7 | Determinism and fail-closed edges. | `test_closure_output_is_deterministic`, `test_a_cited_invariant_absent_from_the_ledger_fails_closed`, `test_a_closure_target_is_never_projected_without_its_root_source` |

## Fixture

`tests/fixtures/scu_2026_12/p2/`:
- `semantics.tar.gz`: the exact `semantics/` tree of `Quantum-L9/.github@95015fcb`, the revision the compiler admits (`product/compiler.py` `_CANONICAL_AUTHORITY_REVISION`).
- `FIXTURE.yaml`: provenance and digests.
- `baseline.json`: the byte-identity baseline.
- `compile_all.py`: the shared compile-everything helper.

The archive is committed into a temporary repository with a fixed identity and fixed dates, so the authority revision, and every receipt, is reproducible.

## P0 witness

- **Approach.** The P0 witness test projects the admitted `contracts-conformance@1` through the default path. Under C6 that path does not close, so the witness's strict xfail stays correct until a `.github` successor profile carries the admitted opt-in. My own test proves the same closure property on the same subject, over the admitted tree, under the opt-in.
- **Removal trigger.** This lane's brief names P2 as the trigger for removing the xfail marker. That conflict was raised to the CTO as a CTO-QUESTION.

## Non-goals

- No `.github` record is written. Successors are CTO-QUESTIONs:
  - the admitted field and protocol name;
  - a projection-engine contract step, if the Foundation wants closure named in the pipeline (P1 Q2);
  - the `strategic-planner-value@1` decision (P1 Q1).
- No schema is edited.
- No transitive closure.
- No LawIR, new node, or pattern work.
