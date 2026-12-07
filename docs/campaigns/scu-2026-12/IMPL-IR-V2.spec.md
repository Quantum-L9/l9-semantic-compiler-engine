# IMPL-IR-V2: candidate `l9.implementation-ir/v2` emission behind a pending-admission gate

Campaign scu-2026-12, lane IMPL-IR-V2. It exists so that CAND-B (the compiler qualification run for `Quantum-L9/.github#316`) can run. The CAND-B receipt found three gaps:

- no v2 emitter existed;
- a candidate revision was refused with `REVISION_MISMATCH`;
- W2 does not reach Stage 14.

This lane closes the first two, and only behind an opt-in.

Operator principle: lawful compilation first, independent proof second, acceptance last. The Foundation CTO's decision on CAND-B (2026-12-06T23:01Z) is binding.

## Bound authority

| Item | Value | Class |
|---|---|---|
| Admitted pin (unchanged) | `Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598` (v3.47.0) | admitted |
| Bound candidate head | `Quantum-L9/.github` `refs/pull/316/head` = `26b0ba5cae3176c6dfb90df15ad9bf1f9596ba33` (AUDIT PASS, relayed 2026-12-07; live head confirmed by `git ls-remote` at rebind) | candidate, audited, not admitted |
| Candidate schema | `semantics/implementation_ir_v2.schema.yaml`, blob `9aeb651446c1b6d3e70cb0d6ae79afe73dcc1753`, `l9.schema/implementation-ir@2` | candidate |
| Candidate binding catalog | `semantics/binding_catalog.yaml`, blob `454e3187b6ce46bd5669452b3f3bf844e97bf8fc` (adds `l9.binding/python-dependency-package@1` with its `selection` block) | candidate |

The lane was drafted against 6567e7a9 (schema blob `4143027d`) and is rebound to the AUDIT PASS head 26b0ba5c. The technology catalog (`153ae7e7`) and the v1 schema (`79f41ae3`) are byte-identical at the candidate head and at the admitted pin.

## Rebind to the audited head (2026-12-07)

Re-verified against `semantics/implementation_ir_v2.schema.yaml` at 26b0ba5c:

- The only change from the draft head is one added semantic rule: a malformed surface entry is never lowered (G1).
- Every other field and mapping used is unchanged: `schema`, `interfaces.public_programmatic_surfaces` items `{id, capability_ref, contract_ref}`, and the v1 fields and rules.
- `V2_RULE_CHECKS` implements every rule the audited schema declares, which is v1 plus two. A test asserts this.

Re-checked after the rebind:

- All six route-condition tests (C1–C6) pass.
- v1 output is byte-identical to origin/main 271b8a2: l9-state IR sha256 `11d03fc6238595e06061b9359f20302944df032dbd99d4d969e3d5f745489186`, receipt `347c44f1b4816619720a9498ec9fd160fa28beb3ab211ea1785fa77dd050d9e4`, the same as at 5b59a66.

The binding's new `selection` block (product_kind, kind_exception, gate_exposure, python_ecosystem, distribution_form) is not consumed by this lane. Stage 14 under the gate takes the target binding named by `--target-binding`. Selection is the E-1 witness's subject.

## Route

The route is modelled on #127 (PHASE-F1-2, the named `reference_closure` gate). #127 is the model here, not the authority.

| Item | Where | What |
|---|---|---|
| Named gate | `passes/implementation.py` `IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE` | `l9.semantic-compiler.gate/implementation-ir-v2-pending-foundation-admission@1`. Its value names the state. |
| Candidate authority | `product/compiler.py` `candidate_implementation_authority` | Reads exactly the v2 schema and the binding catalog at an explicit 40-hex candidate revision, from a separate candidate object store. Both are strictly preflighted (`strict_candidate_preflight`). The schema must be `l9.schema/implementation-ir@2`, `successor_of` `@1`, and have `schema.const` `l9.implementation-ir/v2`. The technology catalog stays the admitted pinned one and must be byte-identical at the candidate revision, otherwise the request is refused. |
| Emission | `passes/implementation.py` `lower_implementation_ir` | Only for the v2 authority: `schema` is `l9.implementation-ir/v2`, and `interfaces.public_programmatic_surfaces` is copied from the manifest entry for entry. It is present exactly when the manifest declares it. All other v1 fields are produced by the same code. |
| Validation | `V2_RULE_CHECKS` | The v1 `RULE_CHECKS` are unchanged, plus one check for the v2 rule `public_programmatic_surfaces_are_exactly_…`. The v1 table is not modified. |
| CLI | `implementation-build --pending-admission-gate G --candidate-authority-root R --candidate-authority-revision REV` | Without the gate: unchanged v1 output. Candidate inputs without the gate, an unknown gate value, or the gate without an exact candidate are refused with `INVALID_REQUEST` before any IR is written. |
| Label | receipt `governing_coordinates.pending_admission`, CLI `pending_admission` | Carries `gate`, `status: IMPLEMENTATION_IR_V2_PENDING_ADMISSION`, `admitted: false`, `operational_realization: not_claimed`, the admitted and candidate revisions, and each candidate catalog (`authority_status: candidate`, blob, sha256, semantic digest). `authority_status` stays `candidate_not_admitted`. |
| Consumer refusal | `product/compiler.py` `refuse_pending_admission` | `verify_implementation_build` (default) and Stage 15 `compile_node` refuse any IR that is not v1, and any receipt carrying the label. Only the gated writer re-reads its own output. |

## Route conditions and their tests (`tests/test_scu_impl_ir_v2_candidate.py`)

| # | Condition | Test |
|---|---|---|
| C1 | The opt-in is off by default and fails closed. | `test_c1_gate_is_off_by_default`, `test_c1_unknown_gate_fails_closed`, `test_c1_candidate_inputs_without_the_gate_are_refused`, `test_c1_gate_without_an_exact_candidate_fails_closed` |
| C2 | Every output under the gate is labelled pending admission. | `test_c2_every_gated_output_is_labelled_pending_admission` |
| C3 | The admitted pin 95015fcb is never moved. | `test_c3_the_admitted_pin_is_never_moved`, `test_c3_a_candidate_that_changes_an_admitted_catalog_is_refused` |
| C4 | `REVISION_MISMATCH` outside the opt-in stays a refusal, and the existing test is unchanged. | `test_c4_candidate_revision_outside_the_gate_stays_revision_mismatch`; `test_c4_the_existing_revision_mismatch_test_is_unchanged` pins the source sha256 of `tests/test_product.py::test_the_replaced_authority_revision_is_no_longer_admitted` |
| C5 | No consumer path can read the output as admitted. | `test_c5_no_consumer_reads_candidate_output_as_admitted` |
| C6 | Nothing claims operational realization. | `test_c6_nothing_claims_operational_realization`. The CLI status under the gate is `pending_admission` or `pending_admission_unresolved`, never `realizable`. Realization needs the Cog rehearsal, which is not this lane. |

Preservation and v1 identity:

- `test_v2_preserves_the_w2_witness_surfaces_field_by_field`: the W2 witness entry is read from `docs/evidence/cog-rebirth-01/W2/run1/product/product-topology.yaml:154-157`. The test asserts those lines.
- `test_v2_preserves_order_and_presence_exactly`.
- `test_v2_validator_refuses_any_departure_from_the_manifest`.
- `test_v2_emission_is_byte_deterministic`.
- `test_default_v1_emission_is_byte_identical_to_main`: the IR and receipt sha256 are pinned from origin/main 5b59a66. IR `11d03fc6238595e06061b9359f20302944df032dbd99d4d969e3d5f745489186`, receipt `347c44f1b4816619720a9498ec9fd160fa28beb3ab211ea1785fa77dd050d9e4`.
- `test_v1_never_carries_public_surfaces_even_when_declared`.

W2 itself does not reach Stage 14 yet (see W2 below). The preservation test therefore puts the W2 witness entry on the l9-state specimen, which does reach Stage 14.

## Schema-undetermined fields and mappings (UNKNOWN, not filled)

| Id | Field or mapping | State |
|---|---|---|
| G1 | A manifest `interfaces.public_programmatic_surfaces` entry with a key missing or extra beyond `{id, capability_ref, contract_ref}` | **Outcome determined by the audited head.** The new rule `a_manifest_public_programmatic_surface_entry_lacking_id_capability_ref_or_contract_ref_or_carrying_any_other_key_is_an_unresolved_realization_and_is_never_lowered_truncated_or_completed` applies, so the entry is never lowered, truncated or completed. Stage 14 refuses with `UNSATISFIED_PRECONDITION` and names each entry; the validator implements the rule (`test_a_malformed_surface_entry_is_never_lowered_truncated_or_completed`). **Still UNKNOWN:** how such an unresolved realization would be represented inside an IR `unresolved[]` entry. The schema gives no `obligation_ref` for a surface, which may lack an `id`, so no IR is produced rather than inventing one. |
| G2 | `composition.root` under `l9.binding/python-dependency-package@1`. The v2 schema requires `composition.root {binding_map: composition_root, disposition}`. The candidate binding maps no `composition_root` and "emits no composition root". The v1 classification therefore records the root as `unresolved`, which is a required-realization blocker for every dependency product. Whether a dependency product's root is exempt, optional or unresolved is not determined by the schema. | UNKNOWN. Not changed: the existing generic classification applies. |
| G3 | The schema's surface-to-port correspondence (the witness surface contract also appears on an inbound port, `:161-164`). The schema records it and does not encode it. | UNKNOWN by design. Nothing is emitted for it. |

## W2 (Cog) at main

Re-checked after #128 (PHASE-F1-1) merged, on compiler main 09d1c37 merged into this branch. Inputs: W2 run1 topology, repository-spec and workflow-spec, with a lock derived at the admitted pin 95015fcb. Command: `implementation-build --target-binding l9.binding/python-gate-node@1`. Result: `UNSATISFIED_PRECONDITION` (resolved-manifest gate). The failed gates are the same as before #128:

| Gate | Cause |
|---|---|
| `repository_structure_realized` | W2's RepositorySpec declares a repository structure (source roots, realized payload) that is not realized in the witness inputs. |
| `unresolved_hard_semantic_gaps_empty`, `unknown_unidentified:0`..`6` | W2's own source-declared unknowns: product-topology U03, U04; repository-spec U02R, U03, U05; workflow-spec U03, U04. |

The fixture and conformance gates (`fixture_ir_valid`, `conformance_ir_valid`) were not the cause. Neither appears among W2's failing gates, so #128 changes nothing for W2.

Named gap **W2-G**: these refusals are product-source gaps in the Cog W2 inputs, not compiler defects. They are not worked around here. Until the W2 sources resolve them, no ImplementationIR (v1 or v2) is lawfully produced for W2, and CAND-B2's W2 v1/v2 digests cannot exist.

## Non-goals

- No IR family other than the Foundation-defined v2 successor.
- No new Node or ProductKind.
- No move of the admitted pin.
- No operational-realization claim.
- No v1 test weakened or edited.

## Stand-down note (2026-12-06, master ruling)

> Historical record. Superseded by the 2026-12-07 unpark and rebind ("Rebind to the audited head" above). Its G1 option (a) and its test name are replaced by the audited rule and `test_a_malformed_surface_entry_is_never_lowered_truncated_or_completed`.

W2-G is parked for the Cog rehearsal as an owner-packet item, so CAND-B2 does not wait on it in this campaign. This lane stands down unpublished. Everything needed to resume it is recorded below.

### Draft state

- Branch `claude/impl-ir-v2`, local only. It is unpublished because it is bound to an unaudited head.
- Based on compiler main 5b59a66. origin/main 09d1c37 (#128) is merged in, without a rebase.
- The candidate v2 emitter, the named gate `l9.semantic-compiler.gate/implementation-ir-v2-pending-foundation-admission@1`, the candidate authority, the pending-admission labels and the consumer refusal are implemented as described above.
- Tests: 21 in `tests/test_scu_impl_ir_v2_candidate.py`, registered in `repo-test-fast`. Locally, together with the Stage 13–15 suites and `tests/test_post_build_conformance_gates.py`: 129 passed, 2 skipped (both skips exist on main). The full suite has not been run, and CI has not run.

### Binding

Bound to `Quantum-L9/.github` `refs/pull/316/head` = `6567e7a9f7889d7500aec5c947d1387d9dc9cb63`, as a DRAFT. #316 is under mandatory remediation (SF-PR-AUDIT-2026-12-06), and this head is not audited.

### W2-G (named gap, parked)

The Cog W2 implementation-build at the admitted pin 95015fcb is refused by the resolved-manifest gate, before and after #128. The failing gates are `repository_structure_realized` and `unresolved_hard_semantic_gaps_empty`, which carry these 7 source-declared unknowns:

| # | Source | Unknown |
|---|---|---|
| 0 | product-topology U03 | exact native WorkflowSpec/RepositorySpec owner authority and workflow contract coordinate support at the selected engine and factory pin |
| 1 | product-topology U04 | Cog-local capability/effect-class ownership, an independent conformance profile, and native target-binding closure |
| 2 | repository-spec U02R | candidate successor name: remote name availability, canonical repository/identity continuity, applicable authority |
| 3 | repository-spec U03 | scope and native validation of the RepositorySpec, the workflow contract coordinate, and exact compiler/factory compatibility |
| 4 | repository-spec U05 | packaging build system, source roots, realized payload, factory regular-product activation compatibility |
| 5 | workflow-spec U03 | verified WorkflowSpec and calculus owner scope (the observed compiler bundle is assumed-admitted for its own build) |
| 6 | workflow-spec U04 | exact executable predicate and realization bindings, native contract identity resolution, independent conformance profile |

These are product-source gaps, not compiler defects, and the fixture/conformance gates are not involved. Emitting directly from product-topology was rejected as declaration-as-proof.

### G1 and G2, restated in full

Schema lines refer to `semantics/implementation_ir_v2.schema.yaml` at 6567e7a9 (blob `4143027d03ccb97b28072208c972445ef1f1cdea`).

**G1.** A ProductManifest `interfaces.public_programmatic_surfaces[]` entry can carry fields beyond `{id, capability_ref, contract_ref}`.
- What the schema says:
  - L148-161 declare an item with exactly those three properties.
  - L33 (`item_shape`) adds no `implementation_ref` and no surface-to-port reference.
  - L329 requires the surfaces to be "preserved entry for entry".
  - L341 requires that the IR "adds no product meaning".
- What the input allows: `product_topology.schema.yaml` @ 95015fcb L195 types the field `interface_entry_list`, which is open.
- The conflict: L329 (exact preservation) contradicts L148-161 together with L341 (declared item shape) for any extra field.
- Options:
  - (a) Refuse. This is the current draft: the entry is preserved exactly, and `implementation_ir_adds_no_product_meaning` refuses it (`test_an_entry_field_the_v2_schema_does_not_declare_is_refused_not_dropped`).
  - (b) Keep only the three declared fields. This drops source content.
  - (c) The Foundation declares the item closed, or adds the fields.
- Recommended: (a) until (c) is decided. (b) would be compiler-local semantics.

**G2.** `composition.root` under `l9.binding/python-dependency-package@1`.
- What the schema says: v2 L217-230 require `composition.root {binding_map: const composition_root, disposition}`.
- What the binding says: in the candidate `binding_catalog.yaml`, the binding (L188, `maps` at L197) maps no `composition_root`. Its rule at L208 is `emits_no_composition_root_process_entrypoint_or_lifecycle_control_because_the_consumer_owns_the_process_lifecycle`.
- The effect: the unchanged v1 classification records the root `unresolved`, which is a required realization blocker. Every dependency product's v2 IR is therefore `pending_admission_unresolved`.
- Options:
  - (a) As is: unresolved, blocking.
  - (b) The Foundation makes the root optional, or adds a non-blocking disposition, for bindings that map no root.
  - (c) The Foundation declares the root not applicable through the binding.
- (b) and (c) need a Foundation change.

### Route-condition tests already written (`tests/test_scu_impl_ir_v2_candidate.py`)

- C1 (the opt-in is off by default and fails closed):
  - `test_c1_gate_is_off_by_default`
  - `test_c1_unknown_gate_fails_closed` (3 cases)
  - `test_c1_candidate_inputs_without_the_gate_are_refused`
  - `test_c1_gate_without_an_exact_candidate_fails_closed`
- C2 (every gated output is labelled pending admission): `test_c2_every_gated_output_is_labelled_pending_admission`
- C3 (the admitted pin never moves):
  - `test_c3_the_admitted_pin_is_never_moved`
  - `test_c3_a_candidate_that_changes_an_admitted_catalog_is_refused`
- C4 (`REVISION_MISMATCH` outside the opt-in stays a refusal):
  - `test_c4_candidate_revision_outside_the_gate_stays_revision_mismatch`
  - `test_c4_the_existing_revision_mismatch_test_is_unchanged`
- C5 (no consumer reads the output as admitted): `test_c5_no_consumer_reads_candidate_output_as_admitted`
- C6 (nothing claims operational realization): `test_c6_nothing_claims_operational_realization`
- Preservation and v1 identity:
  - `test_carried_v2_schema_is_the_exact_candidate_blob`
  - `test_default_v1_emission_is_byte_identical_to_main`
  - `test_v1_never_carries_public_surfaces_even_when_declared`
  - `test_v2_preserves_the_w2_witness_surfaces_field_by_field`
  - `test_v2_preserves_order_and_presence_exactly`
  - `test_v2_validator_refuses_any_departure_from_the_manifest`
  - `test_an_entry_field_the_v2_schema_does_not_declare_is_refused_not_dropped`
  - `test_v2_emission_is_byte_deterministic`

### What remains

1. Rebind to the audited #316 head once it holds AUDIT PASS. Update `_CANDIDATE_HEAD`, the carried `_V2_SCHEMA_TEXT` bytes and `_V2_SCHEMA_BLOB` in the test, and the Bound authority table above. Then re-run the tests.
2. Find a witness that reaches Stage 14: W2 after its owner resolves W2-G, or another witness the Foundation names.
3. Publish the lane's single PR with `PR_REMEDIATE=0 l9 pr`, then rerun CAND-B under the gate. The receipt needs:
   - v2 and v1 digests;
   - the field-by-field preservation table;
   - candidate labels;
   - the admitted-closure check;
   - two byte-identical runs;
   - an observation-only verdict.
4. Get answers to G1 and G2.
