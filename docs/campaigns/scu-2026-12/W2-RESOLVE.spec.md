# W2-RESOLVE: lawful resolution of the Cog W2 witness preconditions

Campaign scu-2026-12, lane W2-RESOLVE (CTO ASSIGN, 2026-12-07). The witness is `docs/evidence/cog-rebirth-01/W2/`.

Starting record: the IMPL-IR-V2 stand-down note (`claude/impl-ir-v2` @ 7ebc98b, `docs/campaigns/scu-2026-12/IMPL-IR-V2.spec.md`). It is reused here, and the prior W4-COG decomposition `docs/evidence/cog-rebirth-01/UNKNOWNS.md` is also reused.

Operator correction (2026-12-07): l9-cognitive-runtime-next is owned by this repository.

Status: **RECORD (docs-only). No W2 input has been edited.** Every unknown below keeps a remainder that no admitted source or owned evidence determines. Those remainders are raised as CTO-QUESTIONs, not cleared.

## Rules this lane holds

- A resolution cites an admitted source at `Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598`, the W2 inputs, owned l9-cognitive-runtime-next material, or the W2 run records.
- Nothing is resolved by declaration. No value is invented to clear a gate.
- Option (c), emitting the IR straight from product-topology, stays rejected.
- `repository_structure_realized` is cleared only by real realized files. The spec is never edited down to clear it.

## Observed facts (re-verified 2026-12-07)

| Fact | Evidence |
|---|---|
| The gate state is unchanged at compiler main 09d1c37 (after #128). | `implementation-build` on W2 at 95015fcb gives `UNSATISFIED_PRECONDITION`. Failed: `repository_structure_realized`, plus `unresolved_hard_semantic_gaps_empty` (`unknown_unidentified:0`..`6`). `fixture_ir_valid` and `conformance_ir_valid` are not among them. |
| `repository_structure_realized` is defined as the existence of every declared semantic, implementation and validation root. | `src/l9_semantic_compiler/product/compiler.py` `_declared_roots_exist`. W2 RS `/repository_structure` declares `implementation_roots: [src/]` and `validation_roots: [tests/]`. |
| `unresolved_hard_semantic_gaps_empty` clears only when no material unknown remains. | `.github@95015fcb semantics/product_topology.schema.yaml` rule `material_unknown_blocks_resolved_product_manifest` (L511). |
| No RepositorySpec schema and no WorkflowSpec or workflow-calculus schema exist at the admitted pin, at `.github` main aa10386, or at #316 6567e7a9. | `git ls-tree semantics/` at each of the three. `product_topology.schema.yaml` L546-548: "The RepositorySpec schema is not owned here". |
| No admitted target binding applies to `product_kind: dependency` at 95015fcb. | `binding_catalog.yaml` has one `applies_to.product_kind`, `node`, at L163. The compiler names it pending: `passes/binding_selection.py:30` `PENDING_ADMISSION = {"dependency": "Quantum-L9/.github#305"}`. #316 carries the candidate `l9.binding/python-dependency-package@1`, which is not admitted. |
| No l9-cognitive-runtime-next source material exists to realize `src/` or `tests/`. | The repository `Quantum-L9/l9-cognitive-runtime-next` does not exist (`list_repos`). This repository holds only the pack (`pack-v0.4/`, semantic sources and evidence, no implementation), the W2–W3 run records and `UNKNOWNS/`. The donor `Quantum-L9/l9-cognitive-runtime@50621935` is a separate repository, outside this lane's repository set. W2 RS `/forbidden` includes `legacy_kernel_migration`. |

## The seven unknowns

Citations marked † are carried from `UNKNOWNS.md` (W4-COG, engine 61236699) and were not re-read in this lane. The others were re-verified above.

| # | Unknown (verbatim head) | Part settled by evidence | Remainder: why it stays UNKNOWN | What would determine it |
|---|---|---|---|---|
| 0 | PT U03: "Exact native WorkflowSpec/RepositorySpec owner authority and workflow contract coordinate support at the selected engine and factory pin" | Workflow contract coordinate support at the engine: W2 run1 `repository-spec.ir.yaml:166-170` binds `l9.cognitive-runtime.contract/mission-demand@1` to `workflow-spec.yaml`, and `repository_source_surfaces_resolved: true` (†) | The RepositorySpec and WorkflowSpec schema owner authority: no such schema exists at the admitted pin. Factory-pin compatibility: l9-repo-template#82 (†) | Admission of the RepositorySpec and WorkflowSpec schemas by the `.github` semantic owner; the factory pin fix (#82) |
| 1 | PT U04: "Cog-local capability/effect-class ownership and independent conformance profile and native target-binding closure" | Capability/effect-class ownership: `.github@95015fcb semantics/capabilities.yaml:27-37,57-58`, `capability_resolution.yaml:36` (†); PT declares `semantic_owner`, `semantic_scope` and `effect_classes` explicitly; `capability_closure_resolved: true` | The independent conformance profile: no `core` profile for `dependency` (l9-conformance#13 †). The native target-binding closure: no admitted dependency binding (`.github#305`, candidate in #316) | An admitted `core` conformance profile for `dependency`; admission of the #316 dependency binding |
| 2 | RS U02R: "Candidate successor name accepted. Verify remote name availability, canonical repository/identity continuity and applicable authority before any future publication; no create permission is claimed." | Identity continuity: `product_topology.schema.yaml:516` `identity_dimensions_must_not_be_collapsed`; RS `product_ref` equals PT `/identity/dimensions/product/identity_ref`; all three identity gates are true (†) | Remote name availability and create permission are publication facts this session cannot observe. The repository does not exist today, so availability is plausible but not established. Applicable authority to create it is not established. | The factory preflight at birth, or an authority that names the publication authority. A reclassification to `non_material` (candidate-0.3) is a semantic-owner decision, see Q2. |
| 3 | RS U03: "Scope and native validation of RepositorySpec, workflow contract coordinate and exact compiler/factory compatibility" | Workflow contract coordinate (as #0). Exact compiler compatibility: W2 lock exit 0, replay byte-identical (†); it holds at 09d1c37 as well (lock exit 0). | Native validation of the RepositorySpec: no admitted schema. Factory compatibility: l9-repo-template#82 (†) | As #0 |
| 4 | RS U05: "Packaging build system, source roots, realized payload and factory regular-product activation compatibility" | Source roots are declared (RS `/repository_structure`) (†) | The build system: RS `/packaging/build_system: unknown`; admitted law gives no default (`binding_catalog.yaml:103-131`, `build_backend_and_build_requirements_must_be_authoritatively_resolved` †). This is DECISION-1, see Q3. The realized payload: no owned source material, see Q1. Factory activation: l9-repo-template#83 (†) | A DECISION-1 ruling; a ruling on the source of the payload; the factory fix (#83) |
| 5 | WS U03: "WorkflowSpec and calculus owner scope must be verified; the observed compiler bundle is assumed-admitted for its own build." | None | No admitted WorkflowSpec schema or workflow calculus. The compiler's own lock is `mode: assumed_admitted_bundle` (`semantics.lock.yaml:6-7`). | Admission of `l9.schema/workflow-spec@1` and `l9.workflow-calculus/global@1` by the `.github` semantic owner |
| 6 | WS U04: "Exact executable predicate and realization bindings, native contract identity resolution, independent conformance profile" | Native contract identity resolution (as #0, †) | No admitted binding lowers WorkflowSpec predicates for a dependency. No `core` profile for `dependency`. | As #1 and #5 |

**Result for (1):** none of the 7 is fully resolved, and none is invented. Every remainder is owned outside this repository (`.github` schema or binding admission, l9-repo-template, l9-conformance, publication), or is a decision listed in the questions below.

## Realization, part (2)

`repository_structure_realized` needs `src/` and `tests/` under the W2 product root. No owned material exists to realize them from (facts table). Creating empty or placeholder roots would satisfy the predicate without realizing anything, so it is not done. See Q1.

## Proof, part (3), and CAND-B2, part (4)

Not reachable until (1) and (2) are resolved. W2 does not pass the resolved-manifest gate at 95015fcb, so no v1 or v2 IR exists for W2, and the CAND-B2 receipt cannot be produced. Neither is forced.

## Decisions and questions (CTO answer, 2026-12-07)

- **DECISION-1, build backend: `setuptools.build_meta`** (src layout). This is an owner decision by the owning repository's CTO, 2026-12-07. The admitted law requires the backend to be authoritatively resolved and gives no default (`.github@95015fcb binding_catalog.yaml:103-131` †).
  - Why: it is the backend the factory's own birth tests exercise (`l9-repo-template@f621f95 tests/integration/test_new_repo_local_birth.py:663`, `tests/integration/test_v2_payload_birth.py:113` †). Choosing it adds no factory-compatibility variable.
  - Rejected alternative: the donor's `hatchling.build`. Donor packaging has no preservation privilege.
  - Analysis: `docs/evidence/cog-rebirth-01/UNKNOWNS.md` § DECISION-1.
  - The W2 RepositorySpec value `/packaging/build_system: unknown` is **not** edited until Q1 allows realization. This spec carries the decision. The remainder of U05 that depends on payload and factory stays open.
- **Q2, U02R reclassification: NO.** Moving the publication remainder to `non_material` would close a gap by declaration. U02R stays material and open. Its remainder owner is the publication authority, checked by the l9-repo-template preflight at birth.
- **Q1, payload source: escalated to the master as an authority question.**
  - The donor `Quantum-L9/l9-cognitive-runtime` is a read-only witness under D5.
  - The RepositorySpec forbids `legacy_kernel_migration`.
  - New code needs a behavior contract, and none is admitted.
  - Empty `src/` and `tests/` stay forbidden.
  - Until Q1 is answered, `repository_structure_realized` stays false.
- **Q4: publish this record now**, docs-only. Waiting for merges is not a route.

## Named external dependencies

| Dependency | Owner | Unknowns it blocks |
|---|---|---|
| Admission of the RepositorySpec schema | `.github` semantic owner | PT U03, RS U03 |
| Admission of `l9.schema/workflow-spec@1` and `l9.workflow-calculus/global@1` | `.github` semantic owner | PT U03, WS U03 |
| Admission of the dependency target binding (`.github#305`, candidate `l9.binding/python-dependency-package@1` in #316) | `.github` binding owner | PT U04, WS U04 |
| Factory engine-pin compatibility (l9-repo-template#82 †) | l9-repo-template | PT U03, RS U03 |
| Factory regular-product activation (l9-repo-template#83 †) | l9-repo-template | RS U05 |
| `core` conformance profile for `dependency` (l9-conformance#13 †) | l9-conformance | PT U04, WS U04 |
| Remote name availability, create permission, publication authority | publication authority (l9-repo-template preflight) | RS U02R |
| Payload source for `src/` and `tests/` (Q1) | master (authority question) | RS U05, gate `repository_structure_realized` |

## CAND-B2: not run

Reason: W2 does not satisfy the resolved-manifest gate at the admitted pin 95015fcb (facts table above). No v1 or v2 ImplementationIR is lawfully produced for W2, so no receipt exists. Emitting from product-topology (option c) is rejected. CAND-B2 runs when W2 passes, under the IMPL-IR-V2 candidate route (`claude/impl-ir-v2`), bound to the audited #316 head.
