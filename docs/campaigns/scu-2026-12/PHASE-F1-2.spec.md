# PHASE-F1-2: compile a candidate `reference_closure` profile outside tests, labelled pending admission

Campaign scu-2026-12. This lane fixes PHASE-AUDIT finding F1-2
(`docs/campaigns/scu-2026-12/PHASE-AUDIT-lifecycle-boundary.md`, merged in #124): the proof gate sat too early.

Operator principle (2026-12-06): lawful compilation first, independent proof second, acceptance last.

## Finding

- `_check_closure_opt_in` refuses a profile that uses the candidate operation `reference_closure` unless the caller is inside `pending_admission_membership_closure()`.
- Only tests and fixtures entered that context. No path outside tests could therefore compile a candidate profile.
- That refusal is phase-4 evidence (admission of `l9.selector-model/global@2`, `Quantum-L9/.github#312`) applied at phase 2.

## Change

| Item | Where | What |
|---|---|---|
| Named gate | `passes/projection.py` `MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE` | `l9.semantic-compiler.gate/membership-closure-pending-foundation-admission@1`. Its value names the state, as A3's `PENDING_ADMISSION_GATE` does. |
| Opt-in | `passes/projection.py` `membership_closure_gate(gate)` | `None` changes nothing. The exact gate enters the existing `pending_admission_membership_closure()` for that call only. Any other value is refused (`INVALID_REQUEST`), so a mistyped gate neither compiles nor is silently ignored. |
| CLI flag | `cli.py` `--pending-admission-gate` on `project`, `compose`, `projection-coordinates` and `verify-projection` | Mirrors A3's `pattern-port-obligations --pending-admission-gate` (`passes/pattern_port_obligations.py`). The four commands are the ones that resolve a projection profile. Without the flag, a profile using the operation is refused at each of them, exactly as before. |
| Report label | `cli.py`, `project` and `compose` stdout, only under the flag | `pending_admission: {gate, operation: reference_closure, status: MEMBERSHIP_CLOSURE_PENDING_ADMISSION}`. The default report has no new key. |

The receipt and provenance labels are not new; the gate only makes them reachable. Under the gate, the closure target's compilation receipt (`verification_basis.criteria.membership_closure`) still carries:
- `pending_admission: MEMBERSHIP_CLOSURE_PENDING_ADMISSION`;
- the candidate pin (`status: candidate_pending_admission`, `repository`, `revision`, `selector_model: l9.selector-model/global@2`);
- every member with its provenance (`explicit` or `required_by:<contract>`).

The receipt's governing coordinate stays the admitted `l9.selector-model/global@1`. `global@2` appears only inside that labelled criterion. Nothing in the output claims admitted status.

`verify-projection` re-derives the closure only under the same gate, so an independent re-check of a candidate artifact is just as explicit as its production.

## Usage

```bash
G=l9.semantic-compiler.gate/membership-closure-pending-foundation-admission@1
l9-semantic-compiler projection-coordinates --authority-root <root> --revision <rev> \
  --repository Quantum-L9/.github --profile <candidate-profile> --pending-admission-gate "$G"
l9-semantic-compiler project <request.yaml> --pending-admission-gate "$G"
l9-semantic-compiler verify-projection --authority-root <root> --revision <rev> \
  --repository Quantum-L9/.github --artifact <artifact.json> --pending-admission-gate "$G"
```

## Unchanged (no relaxation)

| Requirement | Where it is enforced | Shown unchanged by |
|---|---|---|
| Without opt-in, a profile using the operation is refused (`UNKNOWN_SEMANTIC_OPERATOR`) | `_check_closure_opt_in` (untouched) | `test_operation_is_refused_outside_the_pending_admission_switch` (kept, unchanged); `test_candidate_successors_are_refused_without_the_pending_admission_switch` (unchanged); `test_cli_refuses_the_candidate_profile_without_the_gate` (new, CLI `project` and `projection-coordinates`); `verify-projection` without the gate in `test_cli_projects_a_candidate_profile_through_the_named_gate` |
| Admitted output is byte-identical | no admitted code path changed | `test_every_admitted_profile_compiles_byte_identically` (unchanged); `test_cli_admitted_output_is_unchanged_by_the_gate` (new: same artifact and receipt bytes with and without the gate, no new report key by default) |
| The operation appears exactly once, among `invariants` selectors, with a `contracts` root | `_check_closure_opt_in` (untouched) | `test_operation_outside_the_invariants_selectors_is_refused` |
| One hop; unresolved or non-string citations fail closed | `close_membership` (untouched) | `test_closure_does_not_follow_a_second_hop`, `test_a_cited_invariant_absent_from_the_ledger_fails_closed`, `test_a_non_string_citation_fails_closed` |
| A closure target is projected only with its pinned root source | `projection_coordinates` / request checks (untouched) | `test_a_closure_target_is_never_projected_without_its_root_source` |
| Selection equivalence, source currentness, payload schema, declared constraints | `verify_projection_artifact` (untouched) | `test_receipt_keeps_its_criteria_and_names_every_member_with_provenance`, `test_closure_does_not_relax_an_admitted_schema_enum`, `test_v2_refuses_a_closure_that_pulls_in_a_non_global_invariant` |
| Succession rules for removed selections | `_succession_criterion` (untouched) | `test_a_dropped_selection_the_closure_does_not_reach_is_still_a_removal` |
| Candidate pin and its bytes | `MEMBERSHIP_CLOSURE_CANDIDATE` (untouched) | `test_candidate_files_are_the_pinned_candidate_bytes`, `test_compiler_names_are_the_candidate_binding_names` |
| Admission of `l9.selector-model/global@2` | the Foundation (`Quantum-L9/.github#312`); the compiler claims none | the receipt's governing `selector_model` stays `global@1`; `global@2` only inside the labelled criterion (new test) |
| `conformance.final_conformance_required`, `final_conformance` / `product_admission` post-build stages, A3/A4 `port_obligation_ir` gate | `passes/birth_requirements.py`, `passes/implementation.py`, `passes/pattern_port_obligations.py`, `passes/obligation_binding_satisfaction.py` | not in this diff |

The gate is scoped to one CLI call. `test_cli_projects_a_candidate_profile_through_the_named_gate` asserts that after the call the operation is refused again in the same process.

## Out of scope

- `schema-synthesize`, through `closure_execution_selectors`, also consults the switch. Its request path is `candidate_synthesis_cli.py`, which is outside this lane's write paths, so that command still refuses the operation without the test-only context. This is recorded, not changed.
- Admission of the selector model is the Foundation's, as are LawIR, new Nodes, pattern families, ProductKinds and IR families.

## Tests

The new tests are in `tests/test_scu_p2_computed_closure.py`, under "PHASE-AUDIT F1-2". They use the CLI only and never use `pending_admission_membership_closure()`.

- `test_cli_gate_names_the_pending_admission_state`
- `test_cli_projects_a_candidate_profile_through_the_named_gate`: covers `projection-coordinates`, `project` and `verify-projection` with the gate; the receipt label; no admitted claim; the gate scoped to the call; `verify-projection` refused without the gate.
- `test_cli_refuses_the_candidate_profile_without_the_gate`
- `test_cli_refuses_an_unknown_gate_value`
- `test_cli_admitted_output_is_unchanged_by_the_gate`

Reproduce: `python -m pytest -q -p no:cacheprovider tests/test_scu_p2_computed_closure.py`.
