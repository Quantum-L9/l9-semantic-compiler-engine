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
| Bound candidate head | `Quantum-L9/.github` `refs/pull/316/head` = `6567e7a9f7889d7500aec5c947d1387d9dc9cb63` | candidate (DRAFT) |
| Candidate schema | `semantics/implementation_ir_v2.schema.yaml`, blob `4143027d03ccb97b28072208c972445ef1f1cdea`, `l9.schema/implementation-ir@2` | candidate |
| Candidate binding catalog | `semantics/binding_catalog.yaml`, blob `15e4df57619b551fd32924ac2b36f263a60c6563` (adds `l9.binding/python-dependency-package@1`) | candidate |

The lane is a DRAFT against 6567e7a9. #316 is under mandatory remediation (SF-PR-AUDIT-2026-12-06). Before publication, this lane rebinds to the remediated #316 head that holds AUDIT PASS: the head above, the carried schema bytes and their blob pin in the test are updated to that head. No CAND-B run counts before the rebind.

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
| G1 | A manifest `interfaces.public_programmatic_surfaces` entry that carries fields beyond `{id, capability_ref, contract_ref}`. The topology schema leaves `interface_entry_list` open, while the v2 item declares three fields, and "preserved exactly" does not say whether extra fields are kept or dropped. | UNKNOWN. Fail-closed: the entry is preserved exactly, and `implementation_ir_adds_no_product_meaning` then refuses the IR (`test_an_entry_field_the_v2_schema_does_not_declare_is_refused_not_dropped`). Nothing is dropped. |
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
