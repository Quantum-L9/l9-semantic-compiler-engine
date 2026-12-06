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
| C4 | The auditor-admission subject needs zero manual membership edits. The operation over `contracts-conformance@1`'s own selectors equals the admitted hand-edited `contracts-conformance@2` selection byte for byte. A fixture-only `auditor-execution@3` (= @1 + the operation) compiles end to end. | `test_closure_reproduces_the_admitted_hand_edited_auditor_successor`, `test_auditor_execution_successor_compiles_through_the_operation`, `test_without_closure_the_auditor_subject_has_the_recorded_gap` |
| C5 | Over all 35 admitted profiles with both classes, the operation reproduces every closed selection exactly. It reports exactly two as not closed: `strategic-planner-value@1` {L9-DERIVED-001} and `contracts-conformance@1` {L9-AUDIT-001}. | `test_operation_reproduces_every_closed_admitted_selection_exactly`, `test_operation_reports_strategic_planner_value_as_not_closed` |
| C6 | No admitted schema's `enum`/`const`/`min_items` is deleted or relaxed. `strategic-planner-value@2` adds L9-DERIVED-001, and the unchanged v1 enum refuses it (P1 Q1). | `test_closure_does_not_relax_an_admitted_schema_enum` |
| C7 | Reachable only through the pending-admission switch, and no admitted profile uses the operation. | `test_operation_is_refused_outside_the_pending_admission_switch`, `test_operation_outside_the_invariants_selectors_is_refused`, `test_no_admitted_profile_uses_the_operation` |
| C8 | Determinism and fail-closed edges. | `test_closure_output_is_deterministic`, `test_a_cited_invariant_absent_from_the_ledger_fails_closed`, `test_a_non_string_citation_fails_closed`, `test_a_closure_target_is_never_projected_without_its_root_source` |
| C9 | The compiler binds exactly the F1 candidate names, pinned by revision and bytes. | `test_candidate_files_are_the_pinned_candidate_bytes`, `test_compiler_names_are_the_candidate_binding_names` |
| C10 | Candidate `auditor-execution@2` derives @1's 23 invariants; candidate `strategic-planner-value@2` derives its 12 plus L9-DERIVED-001. Both are refused without the switch. | `test_candidate_auditor_execution_derives_the_same_23_invariants_as_its_predecessor`, `test_candidate_strategic_planner_value_derives_its_12_plus_l9_derived_001`, `test_candidate_successors_are_refused_without_the_pending_admission_switch` |
| C11 | PROJECTION-014 succession with closure: a dropped exact-id invariant selector counts as kept only while the closure still selects that record. A record the closure does not reach (`L9-SCOPE-001`) remains a declared removal. | `test_candidate_successors_preserve_their_predecessor_selections`, `test_a_dropped_selection_the_closure_does_not_reach_is_still_a_removal` |
| C12 | The compiler renders the `/v2` payload schemas (ADR-043 D7 route) and they reproduce byte for byte. `strategic-planner-value@2` projects and its `@2` composition composes against them end to end. | `test_rendered_v2_schemas_are_reproduced_byte_identically`, `test_candidate_strategic_planner_value_v2_projects_and_composes` |
| C13 | `/v2` preserves every non-membership v1 constraint at its v1 site (F117-1/F117-2/F117-3), drops only the listed SELECTION-MEMBERSHIP constraints, and refuses a closure that pulls in a non-global invariant. | `test_v2_preserves_every_non_membership_v1_constraint_at_its_site`, `test_every_dropped_v1_constraint_exists_in_v1`, `test_rendered_v2_carries_v1_normative_consts_at_their_sites`, `test_v2_refuses_a_closure_that_pulls_in_a_non_global_invariant`, `tests/scu_2026_12_audit/test_audit_117_*` |

## F1 candidate binding and `/v2` rendering

- **Synthesis path.**
  - Schema synthesis now executes `reference_closure` as its closure-expanded selectors in both places it evaluates selectors: binding grammar pre-projection, and candidate synthesis.
  - The declared selectors remain the provenance identity.
  - `closure_execution_selectors` is the single helper. Profiles without the operation are unchanged, and the existing synthesis suites pass.
- **Render.**
  - `tests/fixtures/scu_2026_12/p2/render_v2.py` runs grammars, catalog and request (`tools/build_schema_grammar_candidate.py`), then synthesis and `registered_schema_documents`. It runs in-process because the switch is context-local.
  - The engine identity is caller-asserted, as synthesis requires: `53babce` (`sha256:415fed1c…` over `git archive src`).
  - Outputs are `rendered/strategic_planner_value_{projection,composition}_v2.schema.yaml`. Both are candidate, not registered, not admitted.
- **Not rendered: `l9.projection.auditor-execution/v2`.** The D7 route renders projection+composition pairs, and `auditor-execution@2` has no composition (ADR-043 D2, RC-037). Open CTO-QUESTION.
- **Constraint carry-forward (CTO decisions on F117-1, F117-2 and F117-3).**
  - **Decision.** `/v2` preserves, at the same record and site, every v1 constraint that is not SELECTION-MEMBERSHIP: `required`, `const`, `additional_properties`, `type`, `pattern`, `enum` and `min_items`. It keeps refusing what v1 refuses and never weakens. v1 stays byte-identical (C2).
  - **Derived, not hand-listed.** `tools/build_schema_grammar_candidate.py` `CARRY_FORWARD["l9.projection/strategic-planner-value@2"]` names the admitted v1 projection and composition schemas. `carried_constraints` walks both (`properties` or `fields`, and `items` as `[*]`), routes each v1 site to the source class whose grammar holds it, and writes every carried keyword into that grammar's `selected` block with a citation to its v1 JSON pointer. A v1 site with no grammar site is reported as `carry_forward_unmapped` in the grammar-draft report; there are none.
  - **Why `selected`, not grammar keywords.** A grammar keyword must hold on the whole source ledger. `invariants.yaml` holds `INV-VALIDATION-MONOTONICITY` (`scope: semantic_foundation_release`, no `owner`), so the invariant-record consts and `required` cannot be grammar keywords (`source_const_mismatch`). They constrain the selected payload.
  - **`selected` block** (`src/l9_semantic_compiler/engine/schema_grammar_projection.py`; generalises the F117-2 `selection_const`).
    - Compiler-local: no `.github` record defines the source-conformance rule. `.github` `semantics/vocabulary.yaml:1354-1361` only describes the candidate dialect, as compiler configuration that stays a candidate in each grammar pack.
    - Keywords: object `required`; array and `string_list` `min_items`; scalar `const` and `enum`. It is not checked against the source ledger.
    - Projection lowers it onto the projected descriptor, then the existing selected-payload check (`_validate_source(selected, result)`) holds every selected record to it, failing closed. A lowered keyword that conflicts with the grammar's own (`selected_constraint_conflict`), or a `required` field the projection does not carry (`selected_required_field_not_projected`), fails closed.
    - Synthesis traces each lowered keyword to its grammar pointer (`derivation: lowered_from_selected`).
    - Grammars that do not declare the block are unchanged: the synthesis and grammar suites pass, and admitted outputs are byte-identical (C2).
  - **v1 constraints `/v2` does not carry** (the complete list; `V2_DROPPED_V1_CONSTRAINTS` in the test module, kept independent of the tool):

    | v1 site | Keyword | Justification |
    |---|---|---|
    | `invariants[*].id` | `enum` | P1 §6 SELECTION-MEMBERSHIP: the invariant id set is `I_effective`, computed by `reference_closure`, which adds `L9-DERIVED-001` by design. |
    | `invariants` | `min_items` | P1 §6 SELECTION-MEMBERSHIP: the count is the size of the computed closure. |
    | `governed_by.invariants[*]` | `enum` | P1 §6 SELECTION-MEMBERSHIP (duplicate): the same ids restated as a value list. `governed_by.invariants` `min_items` is carried. |
    | `relocated_additional_candidate_semantics.L9-SV-015…020.governing_invariants[*]` (6 sites) | `enum` | P1 §6 SELECTION-MEMBERSHIP (referential): its domain is "the selected invariant set". Each `min_items: 1` (STRUCTURAL) is carried. |
    | `schema` (payload root) | all | v1 payload-identity marker. Source-class dispatch binds the schema from the verified profile, never from a payload field (PROJECTION-017). |
    | composition root `required` (the namespace list) | `required` | Namespace coverage. `validate_composition_payload` requires the namespace set to equal the declared source classes exactly. |

    - `contracts[*].id` `enum` (P1 SELECTION-MEMBERSHIP, duplicate) is carried: the contract selection is unchanged by closure, so carrying it is strictly stronger.
    - Equivalences, not differences: v1 objects are open (`schema_violations` ignores undeclared keys), so v1's implicit `additional_properties: true` is `/v2`'s explicit one; a v1 `array` of `string` items is a `/v2` `string_list`, whose items are non-empty strings in both.
    - v1 states no `pattern`; the generic test still checks it.
  - **Proof.**
    - `test_v2_preserves_every_non_membership_v1_constraint_at_its_site` walks every v1 site in both schemas and compares each keyword at the same `/v2` record and site; `required` may only grow. `test_every_dropped_v1_constraint_exists_in_v1` keeps the drop list honest.
    - `test_v2_refuses_a_closure_that_pulls_in_a_non_global_invariant` makes a selected contract cite `INV-VALIDATION-MONOTONICITY`. The closure pulls it in, and the `/v2` schema refuses the payload with nothing emitted, as v1 does.

## Fixture

`tests/fixtures/scu_2026_12/p2/`:
- `semantics.tar.gz`: the exact `semantics/` tree of `Quantum-L9/.github@95015fcb`, the revision the compiler admits (`product/compiler.py` `_CANONICAL_AUTHORITY_REVISION`).
- `FIXTURE.yaml`: provenance, digests and the closure census.
- `baseline.json`: the byte-identity baseline.
- `compile_all.py`: the shared compile-everything helper.
- `candidate/`: the two F1 candidate files, byte-exact, pinned in `FIXTURE.yaml#candidate`.
- `render_v2.py`, `rendered/`: the `/v2` render driver and its outputs, pinned in `FIXTURE.yaml#rendered`.

The archive is committed into a temporary repository with a fixed identity and fixed dates, so the authority revision, and every receipt, is reproducible.

## P0 witness

- **Approach.** The P0 witness projects the admitted `contracts-conformance@1` through the default path. Under C7 that path does not close, so its strict xfail stays correct until a `.github` successor profile uses the admitted operation. C4 proves the same closure on the same subject.
- **Open question.** The brief names P2 as the trigger for removing the xfail marker; that conflict is with the CTO as a CTO-QUESTION.
- **Schema dependency.** `contracts-conformance@1` binds a dispatch payload schema to its own exact ref. An opt-in successor of it therefore needs its own registered schema at the Foundation.

## Non-goals

- No `.github` record is written. These are CTO-QUESTIONs:
  - admission of the F1 operation and successors (operator batch decision);
  - a projection-engine pipeline step, if wanted (P1 Q2);
  - the `strategic-planner-value` schema decision (P1 Q1).
- No schema is edited.
- No transitive closure.
- No LawIR, new node, or pattern work.
